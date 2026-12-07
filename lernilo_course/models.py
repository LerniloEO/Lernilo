import uuid

from sqlmodel import SQLModel, Field


class SentenceTag(SQLModel, table=True):
    sentence_key: str = Field(primary_key=True, foreign_key="sentence.id")
    tag: str = Field(primary_key=True)


class Sentence(SQLModel, table=True):
    id: str = Field(primary_key=True)
    content: str
    author: str
    lang: str = Field("epo")


class SentenceTranslationLink(SQLModel, table=True):
    sentence_id: str = Field(foreign_key="sentence.id", primary_key=True)
    translation_id: str = Field(foreign_key="sentence.id", primary_key=True)


class SupportedLanguage(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str


class Unit(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, unique=True)
    lang: str = Field(foreign_key="supportedlanguage.id", primary_key=True)

    order_id: int
    name: str

    new_tags: str = Field()
    new_sentences: str = Field()

    example_sentences: str


class DictionaryEntry(SQLModel, table=True):
    word: str = Field(primary_key=True)
    lang: str = Field(primary_key=True)
    translation: str = Field(primary_key=True)


class Licence(SQLModel, table=True):
    id: int = Field(primary_key=True)
    text: str
    use: str
