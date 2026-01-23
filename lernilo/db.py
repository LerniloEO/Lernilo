import os
from contextlib import contextmanager, asynccontextmanager

import dotenv
from fastapi import FastAPI
from sqlmodel import create_engine, Session, SQLModel

dotenv.load_dotenv()

SECRET_KEY = os.getenv("LERNILO_SECRET_KEY")
if SECRET_KEY is None:
    raise EnvironmentError("'LERNILO_SECRET_KEY' is missing!")

engine = create_engine(os.getenv("LERNILO_DB_URL"))
if engine is None:
    raise EnvironmentError("'LERNILO_DB_URL' is missing!")


@asynccontextmanager
async def lifespan(app: FastAPI):
    SQLModel.metadata.create_all(engine)
    yield


def get_session():
    with Session(engine) as session:
        yield session


get_session_context_manager = contextmanager(get_session)
