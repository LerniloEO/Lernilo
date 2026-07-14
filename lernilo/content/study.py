import random

from fsrs import Rating
from sqlalchemy import func
from sqlmodel import Session, select, delete

from .models import Sentence, CurrentUnit, Unit, Question, Translation, get_translation
from .polyfsrs import LerniloPolyFSRS
from ..db import engine
from ..models import User


def introduce_sentences(session: Session, user: User, sentence_ids):
    sentences = session.exec(select(Sentence).where(Sentence.id.in_(sentence_ids))).all()

    poly_fsrs = LerniloPolyFSRS(user.id, engine)
    poly_fsrs.register_options(sentences)


def introduce_unit(session: Session, user: User, unit: Unit, current_unit: bool = True):
    new_sentences = unit.new_sentences.split(",")
    introduce_sentences(session, user, new_sentences)

    if current_unit:
        session.exec(delete(CurrentUnit).where(CurrentUnit.user_id == user.id))
        session.add(CurrentUnit(user_id=user.id, unit_id=unit.id))
        session.commit()


def introduce_next_unit(session: Session, user: User) -> bool:
    """
    Introduce the next unit

    Returns:
        Whether the course is finished.
    """
    current_unit = session.get(Unit, session.get(CurrentUnit, user.id).unit_id)
    current_unit_order_id = current_unit.order_id

    next_order_id = current_unit_order_id + 1
    next_unit = session.exec(select(Unit).where(Unit.order_id == next_order_id)).first()
    if next_unit is None:
        return True

    introduce_unit(session, user, next_unit)
    return False


def should_introduce_next_unit(session: Session, user: User) -> bool:
    poly_fsrs = LerniloPolyFSRS(user.id, engine)
    current_unit_id = session.get(CurrentUnit, user.id).unit_id
    new_tags = session.get(Unit, current_unit_id).new_tags.split(",")

    min_retrievability = 1

    for tag in new_tags:
        card = poly_fsrs._get_or_create_card(session, tag)
        min_retrievability = min(poly_fsrs.scheduler.get_card_retrievability(card), min_retrievability)

    # TODO:
    #  As of now, the retrievability of a card, which was reviewed for the first time in the last 24 hours, is always 1.
    #  This means that even cards, the user couldn't remember at the beginning, will result in returning True.
    #  This is currently fixed by only returning True if the retrievability is less than 1. Since it is not possible to
    #  start complete a unit the same day it was first created, this is only a temporary solution.

    return 0.9 < min_retrievability < 1.0


SENTENCES_PER_LESSON = 10


def practice(session: Session, user: User):
    poly_fsrs = LerniloPolyFSRS(user.id, engine)

    num_sentences = min(poly_fsrs.num_options, SENTENCES_PER_LESSON)

    for i, sentence in enumerate(poly_fsrs.get_next_best(n=num_sentences)):
        translation = get_translation(session, sentence, "deu")
        if translation is not None:
            options = session.exec(
                select(Translation)
                .where(Translation.id != translation.id)
                .order_by(func.random())
                .limit(4)
            ).all()
            options = [option.content for option in options] + [translation.content]

            random.shuffle(options)
            correct_index = options.index(translation.content)

            print(options, correct_index)
        else:
            options = ["✓", " ", " ", " "]
            correct_index = 0

        question = Question(question=sentence.content, options=options, correct=correct_index)
        answer = yield (i, num_sentences), question

        is_correct = question.is_correct(answer)

        poly_fsrs.poly_review(sentence, Rating.Easy if is_correct else Rating.Again)

        yield is_correct
