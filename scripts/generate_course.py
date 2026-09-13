import time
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


def get_buildable_sentences(sentences: pd.DataFrame, tags):
    return sentences[sentences["tags"].apply(lambda t: t.issubset(tags))]


@dataclass
class Unit:
    tags: list[str]
    sentences: list[str]


@contextmanager
def status(desc: str = "Working..."):
    print(desc, end="")
    yield
    print("Done")


def get_language_name(lang_code):
    lang = Language.get(lang_code)
    return lang.autonym(), lang.display_name()


def generate_units(sentences):
    buildable_sentence_ids = set()
    all_tags = set()

    sentence_tag_list = sentences["tags"].to_list()

    for new_tags in batched(calc_tag_order(sentence_tag_list), NEW_TAGS_PER_UNIT):
        all_tags.update(new_tags)
        updated_buildable_sentence_ids = set(
            get_buildable_sentences(sentences, all_tags)["sentence_id"].to_list()
        )
        new_buildable_sentence_ids = updated_buildable_sentence_ids - buildable_sentence_ids
        buildable_sentence_ids = updated_buildable_sentence_ids

        yield Unit(tags=new_tags, sentences=new_buildable_sentence_ids)


def load_translation_links():
    links = pd.read_csv(SOURCE_PATH / "links.csv", quoting=3, encoding="utf-8", sep="\t")
    links.columns = ["from", "to"]
    return links


def read_translations(path: Path):
    translations = pd.read_csv(
        path, sep="\t", quoting=3, encoding="utf-8"
    )
    translations.columns = ["sentence_id", "sentence", "translation_id", "translation", "translation_author"]
    return translations


def load_translations():
    for translation_path in TRANSLATION_BASE_PATH.glob("???.tsv"):
        lang = translation_path.stem
        yield lang, get_language_name(lang), read_translations(translation_path)


def load_sentences():
    sentences_detailed = pd.read_csv(SOURCE_PATH / "sentences_detailed.csv", quoting=3, encoding="utf-8",
                                     sep="\t")
    sentences_detailed.columns = ["sentence_id", "lang", "sentence", "author", "created", "modified"]
    return sentences_detailed.drop(columns=["created", "modified"])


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
                (TRANSLATION_BASE_PATH / str(lang)).with_suffix(".tsv"),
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

    with (Session(engine) as session):
        sentences = []
        sentence_ids: set[str] = set()

        sentence_tags = {}

        for i, (id_, sentence, author, tags) in tqdm(
                tagged_sentences.iterrows(),
                total=len(tagged_sentences),
                desc="Adding sentences"
        ):
            sentences.append(
                Sentence(id=str(id_), content=sentence, author=author)
            )
            sentence_ids.add(str(id_))
            sentence_tags[str(id_)] = tags

        with status("Saving sentences..."):
            session.add_all(sentences)
            session.commit()

        # SentenceTags are committed in batches to save RAM (ca. 6 GB)
        tag_batches = 10
        tag_batches_has_rest = len(sentence_ids) % tag_batches != 0
        for batch in tqdm(
                batched(sentence_tags.items(), len(sentence_ids) // 10),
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
            translation_links: list[SentenceTranslationLink] = []

            print()
            print(f"Processing {translation_display_name} ({translation_name})...")

            # Remove translations without sentences
            translation_length_before = len(translations)
            translations = translations[translations["sentence_id"].astype(str).isin(sentence_ids)]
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
                            id=str(row.translation_id),
                            content=row.translation,
                            lang=lang,
                            author=str(row.translation_author)
                        )
                    )
                    seen_translation_ids.add(row.translation_id)

                translation_links.append(
                    SentenceTranslationLink(
                        sentence_id=str(row.sentence_id),
                        translation_id=str(row.translation_id),
                        translation_lang=lang
                    )
                )

            session.add_all(translation_rows)
            session.commit()
            session.add_all(translation_links)
            session.commit()

    took = time.perf_counter() - start_time
    took_minutes = int(took // 60)
    took_seconds = took % 60
    print()
    print(f"Finished in {took_minutes} minutes and {took_seconds:.2f} seconds")


if __name__ == '__main__':
    main()
