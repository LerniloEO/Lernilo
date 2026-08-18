from uuid import UUID

from fastapi import HTTPException, Query
from sqlmodel import select, Session, func

from .content.models import SupportedLanguage
from .content.progress import change_user_lang
from .models import User, UserCreate, UserUpdate, UsersPublic, UserUpdateMe
from .security import get_password_hash, verify_password


def get_user_by_id(session: Session, id_: UUID):
    return session.get(User, id_)


def get_user_by_email(session: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email)
    return session.exec(statement).first()


def validate_language_exists(session: Session, lang: str):
    statement = select(SupportedLanguage).where(SupportedLanguage.id == lang)
    if not session.exec(statement).first():
        raise HTTPException(status_code=400, detail=f"Language '{lang}' not found")


def get_users(session: Session, offset: int = 0, limit: int = Query(100, le=1000),
              email: str | None = None) -> UsersPublic:
    count_statement = select(func.count()).select_from(User)
    base_query = select(User)

    if email is not None:
        count_statement = count_statement.where(User.email == email)
        base_query = base_query.where(User.email == email)

    count = session.exec(count_statement).one()
    users = session.exec(base_query.offset(offset).limit(limit)).all()

    return UsersPublic(users=users, count=count)  # type: ignore


def create_user(session: Session, user_create: UserCreate) -> User:
    db_object = User.model_validate(user_create, update={"hashed_password": get_password_hash(user_create.password)})
    session.add(db_object)
    session.commit()
    session.refresh(db_object)
    return db_object


def _update_user_in_db(session: Session, db_user, user_data, extra_data=None):
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def update_user(session: Session, db_user: User, update_data: UserUpdate):
    if update_data.lang is not None:
        validate_language_exists(session, update_data.lang)
        change_user_lang(session, db_user, update_data.lang)
    user_data = update_data.model_dump(exclude_unset=True, exclude={"lang"})
    extra_data = {}
    if "password" in user_data:
        password = user_data["password"]
        hashed_password = get_password_hash(password)
        extra_data["hashed_password"] = hashed_password
    return _update_user_in_db(session, db_user, user_data, extra_data)


def user_update_me(session: Session, db_user: User, update_data: UserUpdateMe):
    if update_data.lang is not None:
        validate_language_exists(session, update_data.lang)
        change_user_lang(session, db_user, update_data.lang)
    return _update_user_in_db(session, db_user, update_data.model_dump(exclude_unset=True, exclude={"lang"}))


def delete_user(session: Session, user: User):
    session.delete(user)
    session.commit()


def authenticate(session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session, email)
    if not db_user:
        return db_user
    if not verify_password(password, db_user.hashed_password):
        return None
    return db_user


def validate_user_not_exist(user: User | None):
    if user:
        raise HTTPException(status_code=409, detail="The user already exists in this system")

    return user


def validate_user_exist(user: User | None):
    if user is None:
        raise HTTPException(status_code=400, detail="User not found")

    return user
