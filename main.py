from pathlib import Path

from typer import Argument, Option, Typer

from lernilo_course.count_program_length import DEFAULT_SUFFIXES, list_grouped_file_lengths
from lernilo_course.generate_course import main as generate_course_main, BuildOptions

app = Typer(help="Generate the Lernilo course")


@app.command("generate-course", help="Generate the course")
def generate_course(
        verbose: bool = Option(False, "-v", "--verbose", help="Enable verbose mode"),
        disable_sentences: bool = Option(False, "-s", "--no-sentence", help="Disable sentence generation"),
        disable_sentence_tags: bool = Option(False, "-t", "--no-sentence-tags",
                                             help="Disable sentences tag generation"),
        disable_dictionary: bool = Option(False, "-d", "--no-dictionary", help="Disable dictionary generation"),
        disable_course: bool = Option(False, "-c", "--no-course", help="Disable course generation"),
        disable_translations: bool = Option(False, "-T", "--no-translations", help="Disable translation generation"),
        output_path: Path = Option(Path.cwd() / "build", "-o", "--output", help="The output path")
):
    generate_course_main(
        verbose=verbose,
        build_options=BuildOptions(
            not disable_sentences,
            not disable_sentence_tags,
            not disable_dictionary,
            not disable_course,
            not disable_translations,
            output_path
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
