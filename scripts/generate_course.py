import itertools
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

import pandas as pd
from sqlmodel import Session
from tqdm import tqdm

from scripts.add_tags import load_tagged_sentences, apply_tags
from scripts.tag_order import calc_tag_order

TRANSLATION_BASE_PATH = Path(__file__).parent / "resources"


def read_translations(path: Path):
    translations = pd.read_csv(
        path, sep="\t", quoting=3, encoding="utf-8"
    )
    translations.columns = ["sentence_id", "sentence", "translation_id", "translation"]
    return translations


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


def generate_units(sentences):
    buildable_sentence_ids = set()
    all_tags = set()

    sentence_tag_list = sentences["tags"].to_list()

    for new_tags in itertools.batched(calc_tag_order(sentence_tag_list), NEW_TAGS_PER_UNIT):
        all_tags.update(new_tags)
        updated_buildable_sentence_ids = set(
            get_buildable_sentences(sentences, all_tags)["id"].to_list()
        )
        new_buildable_sentence_ids = updated_buildable_sentence_ids - buildable_sentence_ids
        buildable_sentence_ids = updated_buildable_sentence_ids

        yield Unit(tags=new_tags, sentences=new_buildable_sentence_ids)


def main(verbose: bool = False):
    from lernilo.db import engine, create_metadata
    from lernilo.content.models import Translation, SentenceTranslationLink, Unit as UnitDB, Sentence, \
        SupportedLanguage, SentenceTag

    with status("Creating tables..."):
        create_metadata()

    with status("Generating tags..."):
        apply_tags()

    tagged_sentences = load_tagged_sentences()

    with (Session(engine) as session):
        sentences = []
        sentence_ids = set()

        sentence_tags = {}

        for i, (id_, sentence, tags) in tqdm(
                tagged_sentences.iterrows(),
                total=len(tagged_sentences),
                desc="Adding sentences"
        ):
            sentences.append(
                Sentence(id=str(id_), content=sentence)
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
            session.add_all(
                SentenceTag(sentence_key=key, tag=tag)
                for key, tags in batch
                for tag in tags
            )
            session.commit()

        for lang, translation_name, translation_path in [
            ("deu", "Deutsch", TRANSLATION_BASE_PATH / "translations_german.tsv"),
            ("por", "Português", TRANSLATION_BASE_PATH / "translations_portuguese.tsv"),
            ("eng", "English", TRANSLATION_BASE_PATH / "translations_english.tsv")
        ]:
            translation_rows: list[Translation] = []
            translation_links: list[SentenceTranslationLink] = []

            print(f"Processing {translation_name}...")

            with status("Loading translations..."):
                translations = read_translations(translation_path)

            # Remove translations without sentences (due to newer translations)
            translation_length_before = len(translations)
            translations = translations[translations["sentence_id"].astype(str).isin(sentence_ids)]
            if verbose:
                print(f"Removed {translation_length_before - len(translations)} sentences without valid sentence IDs")

            sentence_count_before = len(tagged_sentences)
            used_sentence_ids = translations["sentence_id"].unique()
            used_sentences = tagged_sentences[tagged_sentences["id"].isin(used_sentence_ids)]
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
                            lang=lang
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

            print()


if __name__ == '__main__':
    main()
