import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Path, WebSocket, status
from fastapi.security import OAuth2PasswordBearer
from jwt_manager import InvalidTokenError, ExpiredTokenError, SignatureVerificationError
from sqlmodel import Session

from lernilo.db import get_session, get_session_context_manager
from lernilo.models.user import User
from lernilo.security import TokenManager
from lernilo.user_manager import get_user_by_id

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login/access-token")

TokenDep = Annotated[str, Depends(oauth2_scheme)]
SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = TokenManager(get_session_context_manager).validate_token(token)
    except (InvalidTokenError, ExpiredTokenError, SignatureVerificationError) as e:
        raise HTTPException(status_code=403, detail="Could not validate credentials")

    user = session.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="The user doesn't have enough privileges")
    return current_user


def get_existing_user(session: SessionDep, user_id: uuid.UUID = Path()) -> User:
    user = get_user_by_id(session, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


UserDep = Annotated[User, Depends(get_existing_user)]


async def get_current_user_ws(
        websocket: WebSocket,
) -> User:
    """
    WebSocket-compatible authentication dependency.
    Extracts token from Authorization header (Bearer <token>)
    """
    auth_header = websocket.headers.get("authorization")
    if auth_header is None or not auth_header.lower().startswith("bearer "):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        raise HTTPException(status_code=403, detail="Token not provided")

    token = auth_header[7:]  # TODO: Remove "Bearer " prefix properly

    try:
        payload = TokenManager(get_session_context_manager).validate_token(token)
    except (InvalidTokenError, ExpiredTokenError, SignatureVerificationError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        raise HTTPException(status_code=403, detail="Could not validate credentials")

    with get_session_context_manager() as session:
        user = session.get(User, payload["sub"])
        if not user:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            raise HTTPException(status_code=404, detail="User not found")
        # Detach user from session to use outside of context
        session.expunge(user)
        return user


CurrentUserWS = Annotated[User, Depends(get_current_user_ws)]

# TODO: add consistency with UserDep vs CurrentUser and CurrentUserWS