import json
import uuid
from collections.abc import Callable, Iterable

from fsrs import Scheduler, Card, Rating
from sqlalchemy import Engine
from sqlmodel import Session, select, func, delete

from .models import SchedulerState, TagCard, SentenceTag, SentenceDueCache, deserialize_card, serialize_card, Sentence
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

    def _get_or_create_card(self, session: Session, tag: str) -> Card:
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

    def _refresh_cache_for_option(self, session: Session, option_key: str):
        self._refresh_cache_for_options(session, [option_key])

    def _refresh_cache_for_options(self, session: Session, option_keys: Iterable[str]):
        if not option_keys:
            return

        # Select all option_keys with their due date
        due_rows = session.exec(
            select(SentenceTag.sentence_key, func.min(TagCard.due))
            .join(TagCard, (TagCard.user_id == SentenceTag.user_id) & (TagCard.tag == SentenceTag.tag))
            .where(SentenceTag.user_id == self.user_id)
            .where(SentenceTag.sentence_key.in_(option_keys))
            .group_by(SentenceTag.sentence_key)
        ).all()
        if not due_rows:
            return

        existing_cache_rows = session.exec(
            select(SentenceDueCache)
            .where(SentenceDueCache.user_id == self.user_id)
            .where(SentenceDueCache.sentence_key.in_(option_keys))
        ).all()
        existing_by_key = {row.sentence_key: row for row in existing_cache_rows}

        for option_key, due_min in due_rows:
            row = existing_by_key.get(option_key)
            if row is None:
                session.add(SentenceDueCache(user_id=self.user_id, sentence_key=option_key, due_min=due_min))
            else:
                row.due_min = due_min

    def _refresh_cache_for_tags(self, tags: set[str]):
        if not tags:
            return

        with Session(self.engine) as session:
            option_keys = session.exec(
                select(SentenceTag.sentence_key)
                .where(SentenceTag.user_id == self.user_id)
                .where(SentenceTag.tag.in_(tags))
                .distinct()
            ).all()
            self._refresh_cache_for_options(session, option_keys)
            session.commit()

    def register_options(self, options: Iterable[Sentence], force: bool = False):
        with Session(self.engine) as session:
            option_to_tags: dict[str, set[str]] = {}
            for option in options:
                option_to_tags[option.id] = set(self.splitter(option))

            option_keys = set(option_to_tags)
            if not option_keys:
                return

            existing_keys = set(
                session.exec(
                    select(SentenceTag.sentence_key)
                    .where(SentenceTag.user_id == self.user_id)
                    .where(SentenceTag.sentence_key.in_(option_keys))
                    .distinct()
                ).all()
            )

            if force:
                keys_to_upsert = option_keys
                if existing_keys:
                    session.exec(
                        delete(SentenceTag)
                        .where(SentenceTag.user_id == self.user_id)
                        .where(SentenceTag.sentence_key.in_(existing_keys))
                    )
            else:
                keys_to_upsert = option_keys - existing_keys

            if not keys_to_upsert:
                return

            all_tags = {tag for key in keys_to_upsert for tag in option_to_tags[key]}
            if all_tags:
                existing_tags = set(
                    session.exec(
                        select(TagCard.tag)
                        .where(TagCard.user_id == self.user_id)
                        .where(TagCard.tag.in_(all_tags))
                    ).all()
                )
                for tag in all_tags - existing_tags:
                    card = Card()
                    session.add(TagCard(user_id=self.user_id, tag=tag, due=card.due, card_json=serialize_card(card)))

            session.add_all(
                SentenceTag(user_id=self.user_id, sentence_key=option_key, tag=tag)
                for option_key in keys_to_upsert
                for tag in option_to_tags[option_key]
            )

            self._refresh_cache_for_options(session, keys_to_upsert)
            session.commit()

    @property
    def num_options(self):
        with Session(self.engine) as session:
            count = session.exec(
                select(func.count()).select_from(Sentence)
                .join(SentenceDueCache, SentenceDueCache.sentence_key == Sentence.id)
                .where(SentenceDueCache.user_id == self.user_id)
            ).one()
            return count

    def _review_tag(self, session: Session, tag: str, rating: Rating):
        card = self._get_or_create_card(session, tag)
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
        self._refresh_cache_for_tags(tags)

    def get_next_best(self, options: Iterable[Sentence] | None = None, n: int = 1):
        if options is None:
            query = (
                select(Sentence)
                .join(SentenceDueCache, SentenceDueCache.sentence_key == Sentence.id)
                .where(SentenceDueCache.user_id == self.user_id)
                .order_by(SentenceDueCache.due_min)
                .limit(n)
            )

            with Session(self.engine) as session:
                return session.exec(query).all()

        else:
            option_by_key = {option.id: option for option in options}
            option_keys = set(option_by_key)

            query = (
                select(SentenceDueCache.sentence_key)
                .where(SentenceDueCache.user_id == self.user_id)
                .where(SentenceDueCache.sentence_key.in_(option_keys))
                .order_by(SentenceDueCache.due_min)
                .limit(n)
            )
            with Session(self.engine) as session:
                next_option_keys = session.exec(query).all()

            return [option_by_key[option_key] for option_key in next_option_keys]


class LerniloPolyFSRS(SQLPolyFSRS):
    def __init__(self, user_id: uuid.UUID, engine: Engine):
        super().__init__(user_id, lambda sentence: get_tags_from_sentence(sentence.content), engine)
