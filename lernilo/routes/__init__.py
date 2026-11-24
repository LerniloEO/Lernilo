import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.cors import CORSMiddleware

from .admin import router as admin_router
from .auth import router as login_router
from .course import router as course_router
from .liked_sentences import router as liked_sentences_router
from .user import router as user_router
from ..db import lifespan

app = FastAPI(title="Lernilo", lifespan=lifespan)

app.include_router(admin_router)
app.include_router(login_router)
app.include_router(user_router)
app.include_router(course_router)
app.include_router(liked_sentences_router)


class Health(BaseModel):
    health: bool = True


@app.get("/health")
def root() -> Health:
    return Health()


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    exc_str = f'{exc}'.replace('\n', ' ').replace('   ', ' ')
    logging.error(f"{request}: {exc_str}")
    content = {'status_code': 422, 'message': exc_str, 'data': None}
    return JSONResponse(content=content, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)
