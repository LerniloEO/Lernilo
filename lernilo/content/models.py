import enum
import json
import uuid
from datetime import datetime
from typing import Literal, Any, Annotated

from fsrs import Card
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from sqlmodel import SQLModel, Field as SQLField, Session, select, func, ForeignKeyConstraint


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

class SentenceBase(SQLModel):
    content: str
    author: str


class Sentence(SentenceBase, table=True):
    id: str = SQLField(primary_key=True)


class SentencePublic(SentenceBase):
    id: str
    translations: list["Translation"] = Field([])


class SupportedLanguage(SQLModel, table=True):
    id: str = SQLField(primary_key=True)
    name: str


class Translation(SQLModel, table=True):
    id: str = SQLField(primary_key=True)
    lang: str = SQLField(primary_key=True)
    content: str
    author: str


class SentenceTranslationLink(SQLModel, table=True):
    sentence_id: str = SQLField(foreign_key="sentence.id", primary_key=True)
    translation_id: str = SQLField(primary_key=True)
    translation_lang: str = SQLField(primary_key=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["translation_id", "translation_lang"],
            ["translation.id", "translation.lang"],
        ),
    )


class CurrentUnit(SQLModel, table=True):
    user_id: uuid.UUID = SQLField(primary_key=True, foreign_key="user.id")
    unit_id: uuid.UUID = SQLField(foreign_key="unit.id")


# Utils related to these models


def deserialize_card(card_json: str) -> Card:
    return Card.from_dict(json.loads(card_json))


def serialize_card(card: Card) -> str:
    return json.dumps(card.to_dict())


# Models for course structure and practice

class ContentInformationDetailed(BaseModel):
    sentences: list[SentencePublic]
    translations: list[Translation]


class ContentInformation(BaseModel):
    sentence_ids: list[str]
    translation_ids: list[str]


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
    content_information: ContentInformation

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


def get_translation(session: Session, sentence: Sentence, lang: str) -> Translation | None:
    translation = session.exec(
        select(Translation)
        .join(
            SentenceTranslationLink,
            SentenceTranslationLink.translation_id == Translation.id
        )
        .where(
            SentenceTranslationLink.sentence_id == sentence.id,
            SentenceTranslationLink.translation_lang == lang,
            Translation.lang == lang
        )
        .order_by(func.random())
        .limit(1)
    ).first()
    return translation


def get_all_translations(session: Session, sentence: Sentence):
    return session.exec(
        select(Translation)
        .join(
            SentenceTranslationLink,
            SentenceTranslationLink.translation_id == Translation.id
        )
        .where(
            SentenceTranslationLink.sentence_id == sentence.id,
        )
    ).all()


class DictionaryEntry(SQLModel, table=True):
    word: str = SQLField(primary_key=True)
    lang: str = SQLField(primary_key=True)
    translation: str = SQLField(primary_key=True)




