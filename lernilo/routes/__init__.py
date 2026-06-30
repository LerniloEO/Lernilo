import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .admin import router as admin_router
from .course import router as course_router
from .login import router as login_router
from .user import router as user_router
from .vocabularies import router as vocab_router, lists_router, practice_router
from ..db import lifespan

app = FastAPI(title="Lernilo", lifespan=lifespan)

app.include_router(admin_router)
app.include_router(login_router)
app.include_router(user_router)
app.include_router(vocab_router)
app.include_router(lists_router)
app.include_router(practice_router)
app.include_router(course_router)


@app.get("/")
def root():
    return True


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    exc_str = f'{exc}'.replace('\n', ' ').replace('   ', ' ')
    logging.error(f"{request}: {exc_str}")
    content = {'status_code': 10422, 'message': exc_str, 'data': None}
    return JSONResponse(content=content, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)
