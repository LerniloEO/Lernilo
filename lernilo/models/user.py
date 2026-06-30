import uuid

from pydantic import EmailStr
from sqlmodel import Field, SQLModel, Relationship


class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_superuser: bool = False
    name: str | None = Field(None, max_length=255)


# Created by admin (so is_superuser exists)
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=255)


# Created by users themselves
class UserSignup(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(max_length=255)


# Admin access
class UserUpdate(UserBase):
    email: EmailStr | None = Field(None, max_length=255)
    password: str | None = Field(None, min_length=8, max_length=255)


class UserUpdateMe(SQLModel):
    name: str | None = Field(None, max_length=255)
    email: EmailStr | None = Field(None, max_length=255)


class ChangePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    lists: list["VocabularyList"] = Relationship(back_populates="owner")
    past_lessons: list["PastLesson"] = Relationship(back_populates="user")


# To be returned via API
class UserPublic(UserBase):
    id: uuid.UUID


class UsersPublic(SQLModel):
    users: list[UserPublic]
    count: int


# Avoid circular imports
from .vocabulary import VocabularyList
from ..content.models import PastLesson
