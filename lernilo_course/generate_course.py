import math
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from itertools import batched
from pathlib import Path

import pandas as pd
from langcodes import Language
from sqlmodel import Session, insert, create_engine, SQLModel
from tqdm import tqdm

from .add_tags import apply_tags
from .dictionary import get_dictionary_entries
from .generate_translations import generate_translations
from .models import SentenceTranslationLink, Unit as UnitDB, Sentence, \
    SupportedLanguage, SentenceTag, DictionaryEntry
from .unit_order import UnitGenerator

RESOURCE_BASE_PATH = Path(__file__).parent / "resources"
SOURCE_PATH = RESOURCE_BASE_PATH / "source"
TRANSLATION_BASE_PATH = RESOURCE_BASE_PATH / "translations"
DEFAULT_OUTPUT_PATH = RESOURCE_BASE_PATH / "output"

NEW_TAGS_PER_UNIT = 10


@contextmanager
def status(desc: str = "Working..."):
    tqdm.write(desc)
    yield


def get_example_sentences(elements: dict, n: int) -> list:
    counts = Counter()
    selected = set()

    for _ in range(n):
        element = min(
            (e for e in elements if e not in selected),
            key=lambda e: sum(counts[p] for p in elements[e]),
        )

        selected.add(element)
        counts.update(elements[element])

    return list(selected)


def get_language_name(lang_code):
    lang = Language.get(lang_code)
    return lang.autonym(), lang.display_name()


@cache
def get_language_code(lang_code_short):
    return Language.get(lang_code_short).to_alpha3()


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


def get_num_translations():
    return len(tuple(TRANSLATION_BASE_PATH.glob("???.tsv")))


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


def generate_dict(session: Session, langs: set[str]):
    rows = []
    seem = set()
    for word, lang, translation in get_dictionary_entries():
        # for word, lang, translation in tqdm(set(get_dictionary_entries()), desc="Adding dictionary items..."):
        lang = get_language_code(lang)
        if lang in langs:
            unique_row = (word, lang, translation)

            if unique_row not in seem:
                seem.add(unique_row)

                row = {"word": word, "lang": lang, "translation": translation}
                rows.append(row)

    if rows:
        session.exec(insert(DictionaryEntry), params=rows)
        session.commit()


@dataclass(frozen=True)
class BuildOptions:
    sentences: bool = True
    sentence_tags: bool = True
    dictionary: bool = True
    course_generation: bool = True

    output: Path = DEFAULT_OUTPUT_PATH


def main(verbose: bool = False, build_options: BuildOptions = BuildOptions()):
    build_options.output.mkdir(parents=True, exist_ok=True)

    start_time = time.perf_counter()

    with status("Creating build dependencies..."):
        tagged_sentences = create_deps(create_translations=False)  # TODO: why is create_translation = False?

    for lang, (translation_name, translation_display_name), translations in tqdm(
            load_translations(),
            total=get_num_translations(),
            desc="Generating...",
            # position=1
    ):
        tqdm.write(f"\nProcessing {translation_display_name} ({translation_name})...")

        # for lang, (translation_name, translation_display_name), translations in load_translations():
        engine = create_engine(f"sqlite:///{build_options.output / f"course_{lang}.db"}")

        SQLModel.metadata.create_all(engine)

        with Session(engine) as session:
            # 1. Build dictionary
            if build_options.dictionary:
                with status("Generating dictionary..."):
                    generate_dict(session, {lang})

            sentences = []
            sentence_ids: set[str] = set()

            sentence_tags = {}

            # Remove translations without sentences
            translation_length_before = len(translations)
            translations = translations[translations["sentence_id"].isin(set(tagged_sentences["sentence_id"]))]
            if verbose:
                tqdm.write(
                    f"Removed {translation_length_before - len(translations)} sentences without valid sentence IDs"
                )

            # Filter only sentences with translations
            sentence_count_before = len(tagged_sentences)
            used_sentence_ids = translations["sentence_id"].unique()
            used_esperanto_sentences = tagged_sentences[tagged_sentences["sentence_id"].isin(used_sentence_ids)]
            if verbose:
                tqdm.write(f"Before {sentence_count_before} After {len(used_esperanto_sentences)}")

            # 2. Add Esperanto sentences
            with status("Adding sentences..."):
                for row in used_esperanto_sentences.itertuples():
                    # for row in tqdm(
                    #         used_esperanto_sentences.itertuples(),
                    #         total=len(used_esperanto_sentences),
                    #         desc="Adding sentences"
                    # ):
                    id_ = row.sentence_id
                    sentences.append(
                        Sentence(id=id_, content=row.sentence, author=row.author)
                    )
                    sentence_ids.add(id_)
                    sentence_tags[id_] = row.tags

                if build_options.sentences:
                    session.add_all(sentences)
                    session.commit()

            # 3. Build SentenceTags (a list of a sentence's tags)
            if build_options.sentence_tags:
                with status("Adding sentence tags..."):
                    # SentenceTags are committed in batches to save RAM
                    # tag_batches = 10
                    # tag_batches_has_rest = len(sentence_ids) % tag_batches != 0
                    batch_size = max(1, math.ceil(len(sentence_ids) / 10))
                    for batch in batched(sentence_tags.items(), batch_size):
                        # for batch in tqdm(
                        #         batched(sentence_tags.items(), batch_size),
                        #         total=tag_batches + tag_batches_has_rest,
                        #         desc="Adding SentenceTags..."
                        # ):
                        rows = [
                            {"sentence_key": key, "tag": tag}
                            for key, tags in batch
                            for tag in tags
                        ]
                        session.exec(insert(SentenceTag), params=rows)
                        session.commit()

            # 4. Generate course (units)
            if build_options.course_generation:
                translation_rows: list[Sentence] = []
                translation_links: list[dict[str, str]] = []

                session.add(SupportedLanguage(id=lang, name=translation_name))
                session.commit()

                tag_count = len(set().union(*used_esperanto_sentences["tags"].to_list()))
                total_units = tag_count // NEW_TAGS_PER_UNIT + (1 if tag_count % NEW_TAGS_PER_UNIT != 0 else 0)

                units = []

                for i, unit in tqdm(
                        enumerate(UnitGenerator(used_esperanto_sentences)),
                        total=total_units,
                        desc="Generating units",
                        position=0
                ):
                    currently_used_sentences = used_esperanto_sentences[
                        used_esperanto_sentences["sentence_id"].isin(unit.sentences)
                    ]

                    units.append(
                        UnitDB(
                            order_id=i,
                            name=f"Unit {i}",
                            new_tags=",".join(unit.tags),
                            new_sentences=",".join(map(str, unit.sentences)),
                            lang=lang,
                            example_sentences=",".join(get_example_sentences(
                                dict(
                                    zip(currently_used_sentences["sentence_id"], currently_used_sentences["tags"])),
                                min(10, len(unit.sentences))
                            ))
                        )
                    )

                session.add_all(units)
                session.commit()

                seen_translation_ids = sentence_ids.copy()

                with status("Adding translations..."):
                    for row in translations.itertuples():
                        # for row in tqdm(
                        #         translations.itertuples(), total=len(translations), desc=f"Adding translations...", position=0
                        # ):
                        if row.translation_id not in seen_translation_ids:
                            translation_rows.append(
                                Sentence(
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
