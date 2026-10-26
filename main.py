from pathlib import Path

import uvicorn
from typer import Argument, Option, Typer

from scripts.count_program_length import DEFAULT_SUFFIXES, list_grouped_file_lengths
from scripts.generate_course import main as generate_course_main, BuildOptions

app = Typer(help="Run the Lernilo API server and utility scripts")


def run_server(host: str, port: int, reload: bool):
    from sqlmodel import SQLModel

    # noinspection PyUnusedImports
    import lernilo.models
    from lernilo.db import engine

    SQLModel.metadata.create_all(engine)
    uvicorn.run("lernilo:api_app", reload=reload, port=port, host=host)


@app.command("run", help="Run the Lernilo API server")
def main(
        host: str = Option("0.0.0.0", "-H", "--host", help="Host to bind the server to"),
        port: int = Option(9000, "-p", "--port", help="Port to bind the server to"),
        reload: bool = Option(False, "-r", "--reload", help="Enable auto-reload on code changes"),
):
    run_server(host, port, reload)


@app.command("generate-course", help="Generate the course and insert it into the database")
def generate_course(
        verbose: bool = Option(False, "-v", "--verbose", help="Enable verbose mode"),
        disable_sentences: bool = Option(False, "-s", "--no-sentence", help="Disable sentence generation"),
        disable_sentence_tags: bool = Option(False, "-t", "--no-sentence-tags",
                                             help="Disable sentences tag generation"),
        disable_dictionary: bool = Option(False, "-d", "--no-dictionary", help="Disable dictionary generation"),
        disable_course: bool = Option(False, "-c", "--no-course", help="Disable course generation")
):
    generate_course_main(
        verbose=verbose,
        build_options=BuildOptions(
            not disable_sentences,
            not disable_sentence_tags,
            not disable_dictionary,
            not disable_course
        )
    )


@app.command("length", help="Count lines of code in a directory")
def count_program_length(
        path: Path = Argument(Path.cwd(), help="Directory to inspect"),
        suffix: list[str] = Option(DEFAULT_SUFFIXES, "-s", "--suffix",
                                   help="File suffix to include; repeat for multiple suffixes"),
):
    list_grouped_file_lengths(path, suffix)


if __name__ == '__main__':
    app()
