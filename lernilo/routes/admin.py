from fastapi import APIRouter, Depends, Query

from lernilo.models import UserCreate, UsersPublic, UserUpdate, User, UserPublic
from lernilo.user_manager import get_user_by_email, create_user, get_users, update_user, \
    validate_user_not_exist, delete_user
from .deps import get_current_active_superuser, SessionDep, UserDep

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_active_superuser)]
)


# Users

@router.post("/register", response_model=UserPublic)
def register(session: SessionDep, user_create: UserCreate):
    validate_user_not_exist(get_user_by_email(session, user_create.email))

    return create_user(session, user_create)


@router.get("/users", response_model=UsersPublic)
def read_users(session: SessionDep, offset: int = 0, limit: int = Query(100, le=1000), email: str | None = None):
    return get_users(session, offset, limit, email)


@router.get("/users/{user_id}", response_model=UserPublic)
def get_user_data(user: UserDep) -> User:
    return user


@router.patch("/users/{user_id}", response_model=UserPublic)
def user_update(session: SessionDep, user: UserDep, user_update_dict: UserUpdate) -> User:
    return update_user(session, user, user_update_dict)


@router.delete("/users/{user_id}")
def user_delete(session: SessionDep, user: UserDep):
    return delete_user(session, user)
