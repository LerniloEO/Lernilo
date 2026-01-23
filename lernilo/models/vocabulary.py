import uuid

from sqlmodel import SQLModel, Relationship, Field


class VocabularyListItem(SQLModel, table=True):
    vocabulary_id: uuid.UUID = Field(foreign_key="vocabulary.id", primary_key=True)
    vocabulary_list_id: uuid.UUID = Field(foreign_key="vocabularylist.id", primary_key=True)

    # vocabulary: "Vocabulary" = Relationship(back_populates="lists")
    # vocabulary_list: "VocabularyList" = Relationship(back_populates="items")


class VocabularyBase(SQLModel):
    source: str
    translation: str


class VocabularyCreate(VocabularyBase):
    list_id: uuid.UUID


class VocabularyUpdate(SQLModel):
    source: str | None = None
    translation: str | None = None
    list_id: uuid.UUID | None = None


class VocabularyPublic(VocabularyBase):
    id: uuid.UUID
    lists: list["VocabularyList"]


class Vocabulary(VocabularyBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    # lists: list["VocabularyListItem"] = Relationship(back_populates="vocabulary")
    lists: list["VocabularyList"] = Relationship(back_populates="items", link_model=VocabularyListItem)


class VocabulariesPublic(SQLModel):
    vocabularies: list[Vocabulary]
    count: int


# Vocabulary Lists


class VocabularyListBase(SQLModel):
    name: str


class VocabularyListCreate(VocabularyListBase):
    pass


class VocabularyListUpdate(SQLModel):
    name: str | None


class VocabularyList(VocabularyListBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    owner_id: uuid.UUID = Field(foreign_key="user.id")

    owner: "User" = Relationship(back_populates="lists")
    # items: list["VocabularyListItem"] = Relationship(back_populates="vocabulary_list")
    items: list["Vocabulary"] = Relationship(back_populates="lists", link_model=VocabularyListItem)


class VocabularyListPublic(VocabularyListBase):
    id: uuid.UUID
    owner: "UserPublic"
    items: list[Vocabulary]


class VocabularyListsPublic(SQLModel):
    lists: list[VocabularyList]
    count: int


# Avoid circular imports
from .user import User, UserPublic
