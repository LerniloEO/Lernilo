import hashlib
from datetime import datetime
from pathlib import Path

from langcodes import Language
from pydantic import BaseModel, Field
from typer import Typer

typer = Typer(name="Uploader", help="Uploads the generated course")

CURRENT_MANIFEST_VERSION = 2


class ManifestLanguage(BaseModel):
    id: str
    name: str
    asset_name: str
    version: str
    size: int = Field(0)
    sha256: str


class Manifest(BaseModel):
    version: int = Field(CURRENT_MANIFEST_VERSION)
    languages: list[ManifestLanguage]


def get_course_languages(course_path: Path):
    for lang_path in course_path.glob("???.db"):
        if lang_path.is_file():
            name = lang_path.stem
            yield name, lang_path


def get_sha_256(file: Path):
    with open(file, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def get_lang_name(lang: str):
    return Language.get(lang).autonym()


def generate_new_manifest(old_manifest: Manifest | None, new_version_id: str, course_path: Path) -> Manifest:
    if old_manifest is None:
        return Manifest(
            languages=[
                ManifestLanguage(
                    id=lang,
                    name=get_lang_name(lang),
                    asset_name=f"{lang}.db",
                    version=new_version_id,
                    size=path.stat().st_size,
                    sha256=get_sha_256(path)
                )
                for lang, path in get_course_languages(course_path)
            ]
        )

    old_languages = {lang.id: lang for lang in old_manifest.languages}

    languages = []

    for lang, path in get_course_languages(course_path):
        sha256 = get_sha_256(path)

        old_lang = old_languages.get(lang, None)
        if old_lang is not None and old_lang.sha256 == sha256 and old_manifest.version == CURRENT_MANIFEST_VERSION:
            # Unchanged
            languages.append(old_lang)

        else:
            languages.append(ManifestLanguage(
                id=lang,
                name=get_lang_name(lang),
                asset_name=f"{lang}.db",
                version=new_version_id,
                size=path.stat().st_size,
                sha256=sha256
            ))

    return Manifest(
        languages=languages
    )


@typer.command()
def main(build_path: Path, last_manifest: Path | None = None, new_version_id: str | None = None):
    new_version = new_version_id or datetime.now().strftime("%Y%m%d%H%M%S%f")

    (build_path / "manifest.json").write_text(
        generate_new_manifest(
            Manifest.model_validate_json(last_manifest.read_text("utf-8")) if last_manifest is not None else None,
            new_version,
            build_path
        ).model_dump_json(),
        "utf-8"
    )


typer()
