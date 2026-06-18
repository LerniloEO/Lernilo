import argparse

import uvicorn
from sqlmodel import SQLModel

# noinspection PyUnusedImports
import lernilo.models
from lernilo.db import engine

SQLModel.metadata.create_all(engine)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run the Lernilo API server')
    parser.add_argument('-H', '--host', type=str, default='0.0.0.0',
                        help='Host to bind the server to (default: 0.0.0.0)')
    parser.add_argument('-p', '--port', type=int, default=9000,
                        help='Port to bind the server to (default: 9000)')
    parser.add_argument('-r', '--reload', action='store_true', default=False,
                        help='Enable auto-reload on code changes (default: False)')

    args = parser.parse_args()

    uvicorn.run("lernilo:api_app", reload=args.reload, port=args.port, host=args.host)
