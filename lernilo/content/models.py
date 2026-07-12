import json
import uuid
from datetime import datetime
from typing import Literal, Any, Annotated

from fsrs import Card
from pydantic import BaseModel, Field
from sqlmodel import SQLModel, Field as SQLField, Relationship, Session, select


class SchedulerState(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    payload_json: str


class TagCard(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    tag: str = SQLField(primary_key=True, )
    due: datetime = SQLField()
    card_json: str


class SentenceTag(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    sentence_key: str = SQLField(primary_key=True)
    tag: str = SQLField(primary_key=True)


class SentenceDueCache(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    sentence_key: str = SQLField(primary_key=True, )
    due_min: datetime = SQLField()


# ↑ is used by PolyFSRS
# ↓ by course practicing

class Sentence(SQLModel, table=True):
    id: str = SQLField(primary_key=True)
    content: str

    introduced_in: uuid.UUID = SQLField(foreign_key="unit.id")


class Translation(SQLModel, table=True):
    id: str = SQLField(primary_key=True)
    lang: str = SQLField()


class SentenceTranslationLink(SQLModel, table=True):
    sentence_id: str = SQLField(foreign_key="sentence.id", primary_key=True)
    translation_id: str = SQLField(foreign_key="translation.id", primary_key=True)
    language: str = SQLField(primary_key=True)


class CurrentUnit(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True, foreign_key="user.id")
    unit_id: uuid.UUID = SQLField(foreign_key="unit.id", unique=True)


# Utils related to these models


def deserialize_card(card_json: str) -> Card:
    return Card.from_dict(json.loads(card_json))


def serialize_card(card: Card) -> str:
    return json.dumps(card.to_dict())


# Models for course structure and practice


class BaseMessage(BaseModel):
    type: str


class QuestionMessage(BaseMessage):
    type: Literal["question"] = "question"

    question_id: int
    total: int
    payload: "Question"


class AnswerMessage(BaseMessage):
    type: Literal["answer"] = "answer"

    question_id: int
    answer: Any


class FeedbackMessage(BaseMessage):
    type: Literal["feedback"] = "feedback"

    question_id: int
    correct: bool


class FinishMessage(BaseMessage):
    type: Literal["finished"] = "finish"


class UnitDoneMessage(BaseMessage):
    type: Literal["unit_done"] = "unit_done"

    course_finished: bool = Field(False)


class Question(BaseModel):
    type: Literal["multiple_choice"] = "multiple_choice"

    question: str
    options: list[str]

    correct: Annotated[int, Field(exclude=True)]

    def is_correct(self, answer: Any):
        answer = int(answer)
        return answer == self.correct


class PastLesson(SQLModel, table=True):
    id: uuid.UUID = SQLField(primary_key=True)
    user_id: uuid.UUID = SQLField(foreign_key="user.id", primary_key=True)
    user: "User" = Relationship(back_populates="past_lessons")
    unit_id: uuid.UUID = SQLField(foreign_key="unit.id")
    unit: "Unit" = Relationship()

    name: str = SQLField(max_length=255)  # TODO: Why length?
    order_id: int = SQLField(index=True)


class UnitBase(SQLModel):
    order_id: int
    name: str


class UnitPublic(UnitBase):
    id: uuid.UUID


class Unit(UnitBase, table=True):
    id: uuid.UUID = SQLField(default_factory=uuid.uuid4, primary_key=True)

    new_tags: str = SQLField()
    new_sentences: str = SQLField()


class CourseStructurePublic(SQLModel):
    course: list[UnitPublic]
    past_lessons: list[PastLesson]


def get_past_lessons(session: Session, user: "User", n: int):
    past_lessons = session.exec(
        select(PastLesson)
        .where(PastLesson.user_id == user.id)
        .order_by(PastLesson.order_id)
        .limit(n)
    ).all()
    return past_lessons


def load_course(session: Session):
    return session.exec(
        select(Unit).order_by(Unit.order_id)
    ).all()


# Avoid circular imports
from ..models.user import User
