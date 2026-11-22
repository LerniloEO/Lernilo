import json
import uuid
from collections.abc import Callable, Iterable
from decimal import Decimal

from fsrs import Scheduler, Card, Rating
from sqlalchemy import Engine
from sqlmodel import Session, select, func, extract, update

from .models import SchedulerState, TagCard, SentenceTag, deserialize_card, serialize_card, Sentence, LearnedSentence
from .tags import get_tags_from_sentence


class SQLPolyFSRS:
    def __init__(
            self,
            user_id: uuid.UUID,
            splitter: Callable[[Sentence], Iterable[str]],
            engine: Engine,
            scheduler: Scheduler | None = None
    ):
        self.user_id = user_id
        self.splitter = splitter
        self.engine = engine

        self.review_logs = []

        if scheduler is not None:
            self.scheduler = scheduler
            self._save_scheduler()
        else:
            self.scheduler = self._load_scheduler()

    def _load_scheduler(self) -> Scheduler:
        with Session(self.engine) as session:
            row = session.get(SchedulerState, self.user_id)
            if row is None:
                scheduler = Scheduler()
                session.add(SchedulerState(user_id=self.user_id, payload_json=json.dumps(scheduler.to_dict())))
                session.commit()
                return scheduler

            return Scheduler.from_dict(json.loads(row.payload_json))

    def _save_scheduler(self):
        payload_json = json.dumps(self.scheduler.to_dict())
        with Session(self.engine) as session:
            row = session.get(SchedulerState, self.user_id)
            if row is None:
                session.add(SchedulerState(user_id=self.user_id, payload_json=payload_json))
            else:
                row.payload_json = payload_json
            session.commit()

    def get_or_create_card(self, session: Session, tag: str) -> Card:
        row = session.get(TagCard, (self.user_id, tag))
        if row is None:
            card = Card()
            session.add(
                TagCard(
                    user_id=self.user_id,
                    tag=tag,
                    due=card.due,
                    card_json=serialize_card(card)
                )
            )
            return card

        return deserialize_card(row.card_json)

    def _save_card(self, session: Session, tag: str, card: Card):
        row = session.get(TagCard, (self.user_id, tag))
        card_json = serialize_card(card)
        if row is None:
            session.add(TagCard(user_id=self.user_id, tag=tag, due=card.due, card_json=card_json))
        else:
            row.due = card.due
            row.card_json = card_json

    def register_options(self, options: Iterable[Sentence]):
        with Session(self.engine) as session:
            option_to_tags: dict[str, set[str]] = {}
            for option in options:
                option_to_tags[option.id] = set(self.splitter(option))

            all_tags = set().union(*option_to_tags.values())

            # TODO:
            #  If all new tags already exist in the database, the user can't finish the current unit, since there is no
            #  new tag. This could be prevented by changing `new` to True for every tag of the unit.

            existing_tags = set(
                session.exec(
                    select(TagCard.tag)
                    .where(TagCard.user_id == self.user_id)
                ).all()
            )

            new_tags = all_tags - existing_tags

            for tag in new_tags:
                card = Card()
                session.add(
                    TagCard(user_id=self.user_id, tag=tag, due=card.due, card_json=serialize_card(card), new=True)
                )

            option_keys = set(option_to_tags)
            existing_learned_sentences = set(
                session.exec(
                    select(LearnedSentence.sentence_key)
                    .where(
                        LearnedSentence.user_id == self.user_id,
                        LearnedSentence.sentence_key.in_(option_keys)
                    )
                ).all()
            )
            new_learned_sentences = option_keys - existing_learned_sentences
            session.add_all(
                LearnedSentence(user_id=self.user_id, sentence_key=option_key)
                for option_key in new_learned_sentences
            )

            session.commit()

    def mark_tags_as_old(self):
        with Session(self.engine) as session:
            session.exec(
                update(TagCard)
                .where(TagCard.user_id == self.user_id)
                .values(new=False)
            )
            session.commit()

    @property
    def num_options(self):
        with Session(self.engine) as session:
            count = session.exec(
                select(func.count()).select_from(Sentence)
                .join(LearnedSentence, LearnedSentence.sentence_key == Sentence.id)
                .where(LearnedSentence.user_id == self.user_id)
            ).one()
            return count

    @property
    def current_learning_tags(self):
        with Session(self.engine) as session:
            tags = session.exec(
                select(TagCard.tag)
                .where(
                    TagCard.user_id == self.user_id,
                    TagCard.new == True
                )
            ).all()
            return tags

    def weakest_tag(self, sentence: Sentence):
        with Session(self.engine) as session:
            return session.exec(
                select(TagCard.tag)
                .join(SentenceTag, SentenceTag.sentence_key == sentence.id)
                .where(TagCard.tag == SentenceTag.tag, TagCard.user_id == self.user_id)
                .order_by(TagCard.due.asc())
                .limit(1)
            ).first()

    def _review_tag(self, session: Session, tag: str, rating: Rating):
        card = self.get_or_create_card(session, tag)
        reviewed_card, log = self.scheduler.review_card(card, rating)
        self._save_card(session, tag, reviewed_card)
        self.review_logs.append(log)

    def poly_review(self, option: Sentence, rating: Rating):
        tags = set(self.splitter(option))
        with Session(self.engine) as session:
            for tag in tags:
                self._review_tag(session, tag, rating)
            session.commit()

        self._save_scheduler()

    def get_next_best(self, options: Iterable[Sentence] | None = None, n: int = 1):
        due_epoch = extract("epoch", TagCard.due)

        min_due = func.min(due_epoch)
        avg_due = func.avg(due_epoch)

        average_weight = Decimal("0.25")

        priority = min_due + average_weight * (avg_due - min_due)

        statement = (
            select(Sentence)
            .join(
                SentenceTag,
                SentenceTag.sentence_key == Sentence.id
            )
            .join(
                LearnedSentence,
                (LearnedSentence.sentence_key == Sentence.id)
                & (LearnedSentence.user_id == self.user_id)
            )
            .join(
                TagCard,
                (TagCard.tag == SentenceTag.tag)
                & (TagCard.user_id == self.user_id)
            )
            .group_by(Sentence.id)
            .order_by(
                priority.asc(),
                func.count(func.distinct(SentenceTag.tag)).desc(),
                Sentence.id.asc()
            )
            .limit(n)
        )

        if options is not None:
            option_by_key = {option.id for option in options}
            statement = statement.where(Sentence.id.in_(option_by_key))

        with Session(self.engine) as session:
            return session.exec(statement).all()


class LerniloPolyFSRS(SQLPolyFSRS):
    def __init__(self, user_id: uuid.UUID, engine: Engine):
        super().__init__(user_id, lambda sentence: get_tags_from_sentence(sentence.content), engine)
