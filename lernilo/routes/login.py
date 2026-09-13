from typing import Annotated

from fastapi import APIRouter, HTTPException, Depends, Response
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_throttle import RateLimiter
from jwt_manager import SignatureVerificationError, ExpiredTokenError, InvalidTokenError
from sqlmodel import Session

from lernilo.db import get_session_context_manager
from lernilo.models import UserPublic, UserSignup, UserCreate, ChangePassword, Token, Tokens, TransferRefreshToken
from lernilo.security import TokenManager, get_password_hash, verify_password
from lernilo.user_manager import get_user_by_email, create_user, authenticate, validate_user_not_exist
from .deps import SessionDep, CurrentUser

RATE_LIMITER_LOGIN = RateLimiter(3, 60)
RATE_LIMITER_SIGNUP = RateLimiter(3, 60)
RATE_LIMITER_RESET_PASSWORD = RateLimiter(3, 60)
RATE_LIMITER_REFRESH = RateLimiter(10, 60)

router = APIRouter(
    prefix="/login", tags=["auth"]
)


@router.post("/signup", response_model=UserPublic, dependencies=[Depends(RATE_LIMITER_SIGNUP)])
def signup(*, session: SessionDep, user_in: UserSignup):
    validate_user_not_exist(get_user_by_email(session, user_in.email))

    user_create = UserCreate.model_validate(user_in)
    user = create_user(session, user_create)
    return user


@router.post("/change-password", dependencies=[Depends(RATE_LIMITER_RESET_PASSWORD)])
def change_password(*, session: SessionDep, password_change: ChangePassword, user: CurrentUser):
    if verify_password(password_change.current_password, user.hashed_password):
        user.hashed_password = get_password_hash(password_change.new_password)

        session.add(user)
        session.commit()
        session.refresh(user)

        TokenManager(get_session_context_manager).invalidate_all_refresh_tokens(user.id)
    else:
        raise HTTPException(400, "Invalid password!")


def basic_login(session: Session, form_data: OAuth2PasswordRequestForm) -> tuple[str, str]:
    user = authenticate(session, form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect email or password")

    token_manager = TokenManager(get_session_context_manager)
    refresh_token = token_manager.create_refresh_token(user.id)
    access_token = token_manager.create_access_token(refresh_token)

    return access_token, refresh_token


@router.post("/login", response_model=Tokens, dependencies=[Depends(RATE_LIMITER_LOGIN)])
def login(session: SessionDep, form_data: Annotated[OAuth2PasswordRequestForm, Depends()]):
    access_token, refresh_token = basic_login(session, form_data)

    return Tokens(access_token=access_token, refresh_token=refresh_token)


@router.post("/access-token")
def login_access_token(*, session: SessionDep, form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
                       response: Response):
    """Login from Swagger UI. Returns a simple access token, not a refresh token. Mobile apps should use /login/login"""

    access_token, refresh_token = basic_login(session, form_data)

    response.set_cookie(
        "refresh_token", refresh_token, TokenManager.REFRESH_TOKEN_EXPIRATION * 60, httponly=True, secure=True,
        samesite="lax"  # Not sure what this means
    )
    return Token(access_token=access_token)


@router.post("/refresh", dependencies=[Depends(RATE_LIMITER_REFRESH)])
def refresh(*, refresh_token: TransferRefreshToken) -> str:
    token_manager = TokenManager(get_session_context_manager)
    try:
        access_token = token_manager.create_access_token(refresh_token.refresh_token)
    except (InvalidTokenError, ExpiredTokenError, SignatureVerificationError):
        raise HTTPException(status_code=403, detail=f"Token refresh failed")
    return access_token


@router.post("/logout")
def logout(*, refresh_token: TransferRefreshToken):
    token_manager = TokenManager(get_session_context_manager)
    try:
        token_manager.logout(refresh_token.refresh_token)
    except (InvalidTokenError, ExpiredTokenError, SignatureVerificationError):
        raise HTTPException(status_code=403, detail=f"Token refresh failed")


@router.get("/test", response_model=UserPublic)
def test_token(current_user: CurrentUser):
    return current_user
