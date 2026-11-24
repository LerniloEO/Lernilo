import enum
import json
import uuid
from datetime import datetime, timezone
from typing import Literal, Any, Annotated

from fsrs import Card
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from sqlmodel import SQLModel, Field as SQLField, Session, select, func


class SchedulerState(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    payload_json: str


class TagCard(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    tag: str = SQLField(primary_key=True)
    due: datetime = SQLField()
    card_json: str
    new: bool = SQLField(False)


class SentenceTag(SQLModel, table=True):
    sentence_key: str = SQLField(primary_key=True, foreign_key="sentence.id")
    tag: str = SQLField(primary_key=True)


class LearnedSentence(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True)
    sentence_key: str = SQLField(primary_key=True)


# ↑ is used by PolyFSRS
# ↓ by course practicing


class Sentence(SQLModel, table=True):
    id: str = SQLField(primary_key=True)
    content: str
    author: str
    lang: str = SQLField("epo")


class SentenceTranslationLink(SQLModel, table=True):
    sentence_id: str = SQLField(foreign_key="sentence.id", primary_key=True)
    translation_id: str = SQLField(foreign_key="sentence.id", primary_key=True)


class SupportedLanguage(SQLModel, table=True):
    id: str = SQLField(primary_key=True)
    name: str


class CurrentUnit(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True, foreign_key="user.id")
    unit_id: uuid.UUID = SQLField(foreign_key="unit.id")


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
    payload: "QUESTION_TYPES"


class AnswerMessage(BaseMessage):
    type: Literal["answer"] = "answer"

    question_id: int
    answer: Any


class FeedbackMessage(BaseMessage):
    type: Literal["feedback"] = "feedback"

    question_id: int
    correct: bool

    correct_answer: Any


class FinishMessage(BaseMessage):
    type: Literal["finish"] = "finish"

    unit_done: bool = Field(False)
    course_finished: bool = Field(False)


class Question(BaseModel):
    type: str
    used_sentences: list[str]

    def is_correct(self, answer: Any) -> bool:
        pass


class MultipleChoiceQuestion(Question):
    type: Literal["multiple_choice"] = "multiple_choice"

    question: str
    options: list[str]

    correct: Annotated[int, Field(exclude=True)]

    def is_correct(self, answer: Any):
        answer = int(answer)
        return answer == self.correct


class WordMissingQuestion(Question):
    type: Literal["word_missing"] = "word_missing"

    question: str
    text_parts: list[str]
    capitalized: bool

    correct: Annotated[str, Field(exclude=True)]

    def is_correct(self, answer: Any) -> bool:
        answer = str(answer).lower().strip()
        correct = self.correct.lower()

        ratio = fuzz.ratio(answer, correct)

        return ratio >= 75  # Allow 1/4 of all characters to be wrong


QUESTION_TYPES = MultipleChoiceQuestion | WordMissingQuestion


class QuestionType(enum.Enum):
    MULTIPLE_CHOICE = enum.auto()
    WORD_MISSING = enum.auto()


class UnitBase(SQLModel):
    order_id: int
    name: str


class UnitPublic(UnitBase):
    id: uuid.UUID

    example_sentences: list[str]


class Unit(UnitBase, table=True):
    id: uuid.UUID = SQLField(default_factory=uuid.uuid4, primary_key=True, unique=True)
    lang: str = SQLField(foreign_key="supportedlanguage.id", primary_key=True)

    new_tags: str = SQLField()
    new_sentences: str = SQLField()

    example_sentences: str


class UnitsPublic(BaseModel):
    units: list[UnitPublic]
    current_unit: uuid.UUID | None


def load_course(session: Session, lang: str = "eng"):
    return session.exec(
        select(Unit).where(Unit.lang == lang).order_by(Unit.order_id)
    ).all()


def load_languages(session: Session):
    languages = session.exec(select(SupportedLanguage)).all()
    return languages


def get_translation(session: Session, sentence: Sentence, lang: str) -> Sentence | None:
    translation = session.exec(
        select(Sentence)
        .join(
            SentenceTranslationLink,
            SentenceTranslationLink.translation_id == Sentence.id
        )
        .where(
            SentenceTranslationLink.sentence_id == sentence.id,
            Sentence.lang == lang
        )
        .order_by(func.random())
        .limit(1)
    ).first()
    return translation


def get_all_translations(session: Session, sentence: Sentence):
    return session.exec(
        select(Sentence)
        .join(
            SentenceTranslationLink,
            SentenceTranslationLink.translation_id == Sentence.id
        )
        .where(
            SentenceTranslationLink.sentence_id == sentence.id,
        )
    ).all()


class DictionaryEntry(SQLModel, table=True):
    word: str = SQLField(primary_key=True)
    lang: str = SQLField(primary_key=True)
    translation: str = SQLField(primary_key=True)


class LikedSentence(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(foreign_key="user.id", primary_key=True)
    sentence_id: str = SQLField(foreign_key="sentence.id", primary_key=True)

    date: datetime = SQLField(default_factory=lambda: datetime.now(timezone.utc))
