import datetime
import uuid
from collections.abc import Callable

import bcrypt
from jwt_manager import JWTManager, InvalidTokenError
from sqlmodel import Session, select, delete

from .db import SECRET_KEY
from .models import ValidRefreshToken

ALGORITHM = "HS256"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())


def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode(), salt=salt).decode()


def timedelta_to_minutes(time: datetime.timedelta) -> int:
    return int(time / datetime.timedelta(minutes=1))


class TokenManager:
    ACCESS_TOKEN_EXPIRATION = timedelta_to_minutes(datetime.timedelta(minutes=15))
    REFRESH_TOKEN_EXPIRATION = timedelta_to_minutes(datetime.timedelta(days=7))

    def __init__(self, session_maker: Callable[[], Session]):
        self.session_maker = session_maker

    def _valid_refresh_token(self, refresh_token_jti):
        with (self.session_maker() as session):
            refresh_token = session.exec(
                select(ValidRefreshToken).where(ValidRefreshToken.jti == refresh_token_jti)
            ).first()
            return refresh_token is not None

    def _mark_token_jti_as_valid(self, refresh_token_jti, user):
        with self.session_maker() as session:
            session.add(ValidRefreshToken(jti=refresh_token_jti, user_id=user))
            session.commit()

    def _mark_token_jti_as_invalid(self, refresh_token_jti):
        with self.session_maker() as session:
            statement = select(ValidRefreshToken).where(ValidRefreshToken.jti == refresh_token_jti)
            token = session.exec(statement).first()
            if token:
                session.delete(token)
                session.commit()

    # Create tokens

    def create_access_token(self, refresh_token):
        payload = self.validate_refresh_token(refresh_token)
        return JWTManager.create_token(
            {"sub": payload["sub"], "jti": str(uuid.uuid4())}, SECRET_KEY, self.ACCESS_TOKEN_EXPIRATION
        )

    def create_refresh_token(self, user: uuid.UUID):
        jti = str(uuid.uuid4())
        self._mark_token_jti_as_valid(jti, user)
        return JWTManager.create_token(
            {"type": "refresh", "sub": str(user), "jti": jti}, SECRET_KEY, self.REFRESH_TOKEN_EXPIRATION
        )

    # Validation

    def validate_token(self, token):
        return JWTManager.validate_token(token, SECRET_KEY)

    def validate_refresh_token(self, refresh_token):
        payload = JWTManager.validate_token(refresh_token, SECRET_KEY)
        jti = payload["jti"]

        if not self._valid_refresh_token(jti):
            raise InvalidTokenError("Token is invalid!")

        if payload.get("type", "") == "refresh":
            return payload

        raise InvalidTokenError("Not a refresh token!")

    def logout(self, refresh_token):
        jti = self.validate_refresh_token(refresh_token)["jti"]
        self._mark_token_jti_as_invalid(jti)

    def invalidate_all_refresh_tokens(self, user: uuid.UUID):
        with self.session_maker() as session:
            session.exec(
                delete(ValidRefreshToken)
                .where(ValidRefreshToken.user_id == user)
            )
            session.commit()
