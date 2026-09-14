import math
import time
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

import pandas as pd
from langcodes import Language
from sqlmodel import Session, insert
from tqdm import tqdm

from scripts.add_tags import apply_tags
from scripts.generate_translations import generate_translations
from scripts.tag_order import calc_tag_order

RESOURCE_BASE_PATH = Path(__file__).parent / "resources"
SOURCE_PATH = RESOURCE_BASE_PATH / "source"
TRANSLATION_BASE_PATH = RESOURCE_BASE_PATH / "translations"

NEW_TAGS_PER_UNIT = 10


@dataclass
class Unit:
    tags: Iterable[str]
    sentences: Iterable[str]


@contextmanager
def status(desc: str = "Working..."):
    print(desc, end="")
    yield
    print("Done")


def get_language_name(lang_code):
    lang = Language.get(lang_code)
    return lang.autonym(), lang.display_name()


def generate_units(sentences: pd.DataFrame):
    buildable_sentence_ids = set()
    known_tags = set()

    sentence_tag_list = sentences["tags"].to_list()
    sentence_ids = sentences["sentence_id"].to_list()
    sentence_tags_by_id = dict(zip(sentence_ids, sentence_tag_list))

    tag_to_sentence_ids: dict[str, set[str]] = {}
    for sentence_id, tags in sentence_tags_by_id.items():
        for tag in tags:
            if tag not in tag_to_sentence_ids:
                tag_to_sentence_ids[tag] = set()
            tag_to_sentence_ids[tag].add(sentence_id)

    missing_tag_count_by_sentence = {
        sentence_id: len(tags) for sentence_id, tags in sentence_tags_by_id.items()
    }

    for new_tags in batched(calc_tag_order(sentence_tag_list), NEW_TAGS_PER_UNIT):
        new_buildable_sentence_ids = set()

        for tag in new_tags:
            if tag in known_tags:
                continue

            known_tags.add(tag)

            for sentence_id in tag_to_sentence_ids.get(tag, ()):
                if sentence_id in buildable_sentence_ids:
                    continue

                missing_tag_count_by_sentence[sentence_id] -= 1
                if missing_tag_count_by_sentence[sentence_id] == 0:
                    buildable_sentence_ids.add(sentence_id)
                    new_buildable_sentence_ids.add(sentence_id)

        yield Unit(tags=new_tags, sentences=new_buildable_sentence_ids)


def load_translation_links():
    links = pd.read_csv(
        SOURCE_PATH / "links.csv",
        quoting=3,
        encoding="utf-8",
        sep="\t",
        dtype=str,
        names=["from", "to"]
    )
    return links


def read_translations(path: Path):
    translations = pd.read_csv(
        path, sep="\t", quoting=3, encoding="utf-8", dtype=str
    )
    translations.columns = ["sentence_id", "sentence", "translation_id", "translation", "translation_author"]
    return translations


def load_translations():
    for translation_path in TRANSLATION_BASE_PATH.glob("???.tsv"):
        lang = translation_path.stem
        yield lang, get_language_name(lang), read_translations(translation_path)


def load_sentences():
    sentences_detailed = pd.read_csv(
        SOURCE_PATH / "sentences_detailed.csv",
        quoting=3,
        encoding="utf-8",
        sep="\t",
        dtype=str,
        usecols=[0, 1, 2, 3],
        names=["sentence_id", "lang", "sentence", "author"]
    )
    return sentences_detailed


def create_deps(verbose=False, create_translations: bool = True):
    """
    Generate and write translations, and return the tagged sentences.

    Returns:
        tagged sentences

    """
    sentences = load_sentences()

    if create_translations:
        for lang, translation in generate_translations(sentences, load_translation_links()):
            translation.to_csv(
                (TRANSLATION_BASE_PATH / lang).with_suffix(".tsv"),
                sep="\t",
                index=False,
                header=False
            )

    return apply_tags(sentences[sentences["lang"] == "epo"], print_stats=verbose).drop(columns=["lang"])


def main(verbose: bool = False):
    from lernilo.db import engine, create_metadata
    from lernilo.content.models import Translation, SentenceTranslationLink, Unit as UnitDB, Sentence, \
        SupportedLanguage, SentenceTag

    start_time = time.perf_counter()

    with status("Creating tables..."):
        create_metadata()

    with status("Creating build dependencies..."):
        tagged_sentences = create_deps()

    with Session(engine) as session:
        sentences = []
        sentence_ids: set[str] = set()

        sentence_tags = {}

        for row in tqdm(
                tagged_sentences.itertuples(),
                total=len(tagged_sentences),
                desc="Adding sentences"
        ):
            id_ = row.sentence_id
            sentences.append(
                Sentence(id=id_, content=row.sentence, author=row.author)
            )
            sentence_ids.add(id_)
            sentence_tags[id_] = row.tags

        with status("Saving sentences..."):
            session.add_all(sentences)
            session.commit()

        # SentenceTags are committed in batches to save RAM (ca. 6 GB)
        tag_batches = 10
        tag_batches_has_rest = len(sentence_ids) % tag_batches != 0
        batch_size = max(1, math.ceil(len(sentence_ids) / 10))
        for batch in tqdm(
                batched(sentence_tags.items(), batch_size),
                total=tag_batches + tag_batches_has_rest,
                desc="Adding SentenceTags..."
        ):
            rows = [
                {"sentence_key": key, "tag": tag}
                for key, tags in batch
                for tag in tags
            ]
            session.exec(insert(SentenceTag), params=rows)
            session.commit()

        for lang, (translation_name, translation_display_name), translations in load_translations():
            translation_rows: list[Translation] = []
            translation_links: list[dict[str, str]] = []

            print()
            print(f"Processing {translation_display_name} ({translation_name})...")

            # Remove translations without sentences
            translation_length_before = len(translations)
            translations = translations[translations["sentence_id"].isin(sentence_ids)]
            if verbose:
                print(f"Removed {translation_length_before - len(translations)} sentences without valid sentence IDs")

            # Filter only sentences with translations
            sentence_count_before = len(tagged_sentences)
            used_sentence_ids = translations["sentence_id"].unique()
            used_sentences = tagged_sentences[tagged_sentences["sentence_id"].isin(used_sentence_ids)]
            if verbose:
                print(f"Before {sentence_count_before} After {len(used_sentences)}")

            session.add(SupportedLanguage(id=lang, name=translation_name))
            session.commit()

            tag_count = len(set().union(*used_sentences["tags"].to_list()))
            total_units = tag_count // NEW_TAGS_PER_UNIT + (1 if tag_count % NEW_TAGS_PER_UNIT != 0 else 0)

            units = []

            for i, unit in tqdm(
                    enumerate(generate_units(used_sentences)),
                    total=total_units,
                    desc="Generating units"
            ):
                units.append(
                    UnitDB(
                        order_id=i,
                        name=f"Unit {i}",
                        new_tags=",".join(unit.tags),
                        new_sentences=",".join(map(str, unit.sentences)),
                        lang=lang
                    )
                )

            session.add_all(units)
            session.commit()

            seen_translation_ids = set()
            for row in tqdm(
                    translations.itertuples(), total=len(translations), desc=f"Adding translations..."
            ):
                if row.translation_id not in seen_translation_ids:
                    translation_rows.append(
                        Translation(
                            id=row.translation_id,
                            content=row.translation,
                            lang=lang,
                            author=row.translation_author
                        )
                    )
                    seen_translation_ids.add(row.translation_id)

                translation_links.append(
                    {
                        "sentence_id": row.sentence_id,
                        "translation_id": row.translation_id,
                        "translation_lang": lang
                    }
                )

            session.add_all(translation_rows)
            session.commit()
            # session.add_all(translation_links)
            session.exec(insert(SentenceTranslationLink), params=translation_links)
            session.commit()

    took = time.perf_counter() - start_time
    took_minutes = int(took // 60)
    took_seconds = took % 60
    print()
    print(f"Finished in {took_minutes} minutes and {took_seconds:.2f} seconds")


if __name__ == '__main__':
    main()
