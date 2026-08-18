from datetime import timedelta, timezone, datetime

from sqlmodel import Session, select, exists, delete

from .models import Sentence, CurrentUnit, Unit, LearnedSentence, SentenceTranslationLink
from .polyfsrs import LerniloPolyFSRS
from ..db import engine
from ..models import User


def introduce_sentences(session: Session, user: User, sentence_ids, mark_tags_as_old: bool = True):
    sentences = session.exec(select(Sentence).where(Sentence.id.in_(sentence_ids))).all()

    poly_fsrs = LerniloPolyFSRS(user.id, engine)
    if mark_tags_as_old:
        poly_fsrs.mark_tags_as_old()
    poly_fsrs.register_options(sentences)


def update_current_unit(session: Session, user: User, unit: Unit):
    if (current_unit := session.get(CurrentUnit, user.id)) is not None:
        current_unit.unit_id = unit.id
        session.add(current_unit)
    else:
        session.add(CurrentUnit(user_id=user.id, unit_id=unit.id))


def introduce_unit(session: Session, user: User, unit: Unit):
    new_sentences = unit.new_sentences.split(",")
    introduce_sentences(session, user, new_sentences, mark_tags_as_old=True)

    update_current_unit(session, user, unit)

    session.commit()


def introduce_next_unit(session: Session, user: User) -> bool:
    """
    Introduce the next unit

    Returns:
        Whether the course is finished.
    """
    current_unit = session.get(Unit, (session.get(CurrentUnit, user.id).unit_id, user.lang))
    current_unit_order_id = current_unit.order_id

    next_order_id = current_unit_order_id + 1
    next_unit = session.exec(select(Unit).where(Unit.order_id == next_order_id, Unit.lang == user.lang)).first()
    if next_unit is None:
        return True

    introduce_unit(session, user, next_unit)
    return False


def should_introduce_next_unit(session: Session, user: User) -> bool:
    poly_fsrs = LerniloPolyFSRS(user.id, engine)
    current_learning_tags = poly_fsrs.current_learning_tags

    min_retrievability = 1

    for tag in current_learning_tags:
        card = poly_fsrs.get_or_create_card(session, tag)

        retrievability = poly_fsrs.scheduler.get_card_retrievability(
            card,
            datetime.now(timezone.utc) + timedelta(days=2)
        )

        print(tag, retrievability)
        min_retrievability = min(retrievability, min_retrievability)

    return 0.9 < min_retrievability


def change_user_lang(session: Session, user: User, lang: str):
    old_lang = user.lang

    print("update language")
    current_unit = session.get(CurrentUnit, user.id)

    user.lang = lang
    session.add(user)

    if current_unit is None:
        print(f"no current unit for user '{user.id}', nothing to migrate")
        return

    old_unit = session.get(Unit, (current_unit.unit_id, old_lang))
    if old_unit is None:
        print("invalid course")
        return  # Invalid course

    # Find corresponding unit in the new language (by order_id)
    new_unit = session.exec(
        select(Unit).where(Unit.lang == lang, Unit.order_id == old_unit.order_id)
    ).first()
    if new_unit is None:
        print("no corresponding unit in target language")
        return  # e.g. switching to a language with fewer units

    # Update current unit to the unit in the new language
    update_current_unit(session, user, new_unit)

    missed_units = session.exec(
        select(Unit)
        .where(
            Unit.lang == lang,
            Unit.order_id < old_unit.order_id
        )
    ).all()

    # Delete all old LearnedSentence to avoid loading a sentence which does not have a translation in the new language
    translation_exists = exists(
        select(1)
        .select_from(SentenceTranslationLink)
        .where(
            SentenceTranslationLink.sentence_id == LearnedSentence.sentence_key,
            SentenceTranslationLink.translation_lang == lang
        )
    )
    session.exec(
        delete(LearnedSentence)
        .where(
            LearnedSentence.user_id == user.id,
            ~translation_exists
        )
    )
    session.commit()

    new_sentences = set()
    for missed_unit in missed_units:
        new_sentences.update(missed_unit.new_sentences.split(","))

    if new_sentences:
        introduce_sentences(session, user, sentence_ids=new_sentences, mark_tags_as_old=True)

    session.commit()
