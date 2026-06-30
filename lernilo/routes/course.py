from fastapi import APIRouter, Depends
from sqlmodel import select
from starlette.websockets import WebSocket

from .deps import CurrentUser, SessionDep, get_current_user_ws, CurrentUserWS
from ..content.models import (
    CourseStructurePublic,
    FinishMessage,
    get_past_lessons,
    load_course,
    QuestionMessage,
    AnswerMessage,
    FeedbackMessage,
    NewUnitMessage,
    Unit,
    CurrentUnit
)
from ..content.study import (
    should_introduce_next_unit,
    introduce_next_unit,
    introduce_unit,
    practice as practice_generator
)

router = APIRouter(prefix="/course")


@router.get("/structure", response_model=CourseStructurePublic)
def get_course(session: SessionDep, user: CurrentUser, n: int = 100):  # TODO: add limit for n
    return {
        "course": load_course(session),
        "past_lessons": get_past_lessons(session, user, n)
    }


@router.websocket("/practice", dependencies=[Depends(get_current_user_ws)])
async def practice(websocket: WebSocket, session: SessionDep, user: CurrentUserWS):
    await websocket.accept()

    if session.get(CurrentUnit, user.id) is None:
        first_unit = session.exec(select(Unit).where(Unit.order_id == 0)).first()
        assert first_unit is not None, "Invalid course: no unit with order id 0"

        introduce_unit(session, user, first_unit)

        session.add(CurrentUnit(user_id=user.id, unit_id=first_unit.id))
        session.commit()

    generator = iter(practice_generator(user))

    while True:
        try:
            (i, total), question = next(generator)
        except StopIteration:
            break

        await websocket.send_json(QuestionMessage(question_id=i, total=total, payload=question).model_dump())
        answer = AnswerMessage.model_validate(await websocket.receive_json())
        assert answer.question_id == i

        is_correct = generator.send(answer.answer)
        await websocket.send_json(FeedbackMessage(question_id=i, correct=is_correct).model_dump())

    if should_introduce_next_unit(session=session, user=user):
        introduce_next_unit(session, user)

        await websocket.send_json(NewUnitMessage().model_dump())

    await websocket.send_json(FinishMessage().model_dump())
    await websocket.close()
