from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select
from starlette.websockets import WebSocket

from .deps import SessionDep, get_current_user_ws, CurrentUserWS
from ..content.models import get_all_translations, Sentence, load_languages, FinishMessage, \
    QuestionMessage, AnswerMessage, FeedbackMessage, UnitDoneMessage, Unit, CurrentUnit, SentencePublic
from ..content.progress import should_introduce_next_unit, introduce_next_unit, introduce_unit
from ..content.study import practice as practice_generator

router = APIRouter(prefix="/course")


@router.get("/languages")
def get_languages(session: SessionDep):
    return load_languages(session)


@router.get("/sentence")
def get_sentence_information(session: SessionDep, sentence_id: str, include_translations: bool = False):
    sentence = session.get(Sentence, str(sentence_id))
    if sentence is None:
        raise HTTPException(status_code=400, detail=f"No sentence with id '{sentence_id}'")

    translations = get_all_translations(session, sentence) if include_translations else []

    return SentencePublic(
        id=sentence_id,
        content=sentence.content,
        author=sentence.author,
        translations=translations
    )


@router.websocket("/practice", dependencies=[Depends(get_current_user_ws)])
async def practice(websocket: WebSocket, session: SessionDep, user: CurrentUserWS):
    await websocket.accept()

    if session.get(CurrentUnit, user.id) is None:
        first_unit = session.exec(select(Unit).where(Unit.order_id == 0, Unit.lang == user.lang)).one()
        assert first_unit is not None, "Invalid course: no unit with order id 0"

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

    if should_introduce_next_unit(session=session, user=user):
        course_finished = introduce_next_unit(session, user)

        await websocket.send_json(UnitDoneMessage(course_finished=course_finished).model_dump())

    await websocket.send_json(FinishMessage().model_dump())
    await websocket.close()
