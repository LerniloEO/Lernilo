import uvicorn
from sqlmodel import SQLModel

# noinspection PyUnusedImports
import lernilo.models
from lernilo.db import engine

SQLModel.metadata.create_all(engine)

if __name__ == '__main__':
    uvicorn.run("lernilo:api_app", reload=False, port=9000, host="0.0.0.0")
