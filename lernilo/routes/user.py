from fastapi import Depends, APIRouter

from lernilo.models import UserUpdateMe, UserPublic
from lernilo.user_manager import user_update_me, delete_user
from .deps import get_current_user, SessionDep, CurrentUser

router = APIRouter(
    tags=["me"], dependencies=[Depends(get_current_user)]
)


@router.get("/me", response_model=UserPublic)
def get_me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserPublic)
def update_me(session: SessionDep, user: CurrentUser, user_update_data: UserUpdateMe):
    return user_update_me(session, user, user_update_data)


@router.delete("/me")
def delete_me(session: SessionDep, user: CurrentUser) -> None:
    return delete_user(session, user)
