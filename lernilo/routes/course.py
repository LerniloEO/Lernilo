from typing import Annotated

from fastapi import APIRouter, Depends, WebSocketException, status
from fastapi.params import Query
from sqlmodel import select
from starlette.websockets import WebSocket

from .deps import SessionDep, get_current_user_ws, CurrentUserWS, CurrentUser
from ..content.dictionary import get_dictionary_entries
from ..content.models import UnitsPublic, UnitPublic, load_course, ContentInformationDetailed, Sentence, load_languages, \
    FinishMessage, QuestionMessage, AnswerMessage, FeedbackMessage, Unit, CurrentUnit, Translation
from ..content.progress import should_introduce_next_unit, introduce_next_unit, introduce_unit
from ..content.study import practice as practice_generator

router = APIRouter(prefix="/course", tags=["course"])


@router.get("/languages")
def get_languages(session: SessionDep):
    return load_languages(session)


@router.get("/content-information")
def get_content_information(
        session: SessionDep,
        sentence_ids: Annotated[list[str] | None, Query()] = None,
        translation_ids: Annotated[list[str] | None, Query()] = None
):
    """Returns all sentences and translations with the given IDs. Only sentences with the given IDs are returned!"""
    sentence_ids = sentence_ids or []
    translation_ids = translation_ids or []

    sentences = session.exec(
        select(Sentence)
        .where(Sentence.id.in_(sentence_ids))
    ).all()

    translations = session.exec(
        select(Translation)
        .where(Translation.id.in_(translation_ids))
    ).all()

    return ContentInformationDetailed(sentences=sentences, translations=translations)


@router.get("/structure")
def get_course_structure(session: SessionDep, user: CurrentUser) -> UnitsPublic:
    course = load_course(session, user.lang)

    current_unit = session.get(CurrentUnit, user.id)
    current_unit_id = current_unit.unit_id if current_unit is not None else course[0].id if course else None

    return UnitsPublic(
        units=[
            UnitPublic(
                order_id=unit.order_id,
                id=unit.id,
                example_sentences=unit.example_sentences.split(","),
                name=unit.name
            ) for unit in course
        ],
        current_unit=current_unit_id
    )


@router.get("/dict")
def get_dict_entry(session: SessionDep, word: str, user: CurrentUser) -> list[str]:
    return [part.translation for part in get_dictionary_entries(session, word, user.lang)]


@router.websocket("/practice", dependencies=[Depends(get_current_user_ws)])
async def practice(websocket: WebSocket, session: SessionDep, user: CurrentUserWS):
    await websocket.accept()

    if session.get(CurrentUnit, user.id) is None:
        first_unit = session.exec(select(Unit).where(Unit.order_id == 0, Unit.lang == user.lang)).one_or_none()
        if first_unit is None:
            raise WebSocketException(code=status.WS_1011_INTERNAL_ERROR, reason="Invalid course")

        introduce_unit(session, user, first_unit)

    generator = iter(practice_generator(session, user))

    while True:
        try:
            (i, total), question = next(generator)
        except StopIteration:
            break

        await websocket.send_json(QuestionMessage(question_id=i, total=total, payload=question).model_dump())
        answer = AnswerMessage.model_validate(await websocket.receive_json())
        assert answer.question_id == i

        is_correct, correct_answer = generator.send(answer.answer)
        await websocket.send_json(
            FeedbackMessage(question_id=i, correct=is_correct, correct_answer=correct_answer).model_dump()
        )

    if unit_done := should_introduce_next_unit(session=session, user=user):
        course_finished = introduce_next_unit(session, user)
    else:
        course_finished = False

    await websocket.send_json(FinishMessage(unit_done=unit_done, course_finished=course_finished).model_dump())
    await websocket.close()
