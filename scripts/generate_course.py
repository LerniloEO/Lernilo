import itertools
from dataclasses import dataclass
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


def main():
    from lernilo.db import engine
    from lernilo.content.models import Translation, SentenceTranslationLink, Unit as UnitDB, Sentence, SupportedLanguage

    print("Generating tags...", end="")
    apply_tags()
    print("Done")

    tagged_sentences = load_tagged_sentences()

    tag_count = len(set().union(*tagged_sentences["tags"].to_list()))
    total_units = tag_count // NEW_TAGS_PER_UNIT + (1 if tag_count % NEW_TAGS_PER_UNIT != 0 else 0)

    units = []

    with (Session(engine) as session):
        for i, unit in tqdm(enumerate(generate_units(tagged_sentences)), total=total_units, desc="Generating units"):
            units.append(
                UnitDB(
                    order_id=i,
                    name=f"Unit {i}",
                    new_tags=",".join(unit.tags),
                    new_sentences=",".join(map(str, unit.sentences))
                )
            )

        session.add_all(units)
        session.commit()

        sentence_to_unit_id = {}
        for unit in units:
            for sentence_id in unit.new_sentences.split(","):
                if sentence_id:
                    sentence_to_unit_id[sentence_id] = unit.id

        sentences = []
        sentence_ids = set()

        for i, (id_, sentence, tags) in tqdm(
                tagged_sentences.iterrows(),
                total=len(tagged_sentences),
                desc="Adding sentences"
        ):
            introduced_in = sentence_to_unit_id.get(str(id_))
            sentences.append(
                Sentence(id=str(id_), content=sentence, introduced_in=introduced_in)
            )
            sentence_ids.add(str(id_))

        print("Saving sentences...", end="")
        session.add_all(sentences)
        session.commit()
        print("Done")

        translation_rows: list[Translation] = []
        translation_links: list[SentenceTranslationLink] = []

        for lang, translation_name, translation_path in [
            ("deu", "Deutsch", TRANSLATION_BASE_PATH / "Satzpaare Esperanto-Deutsch - 2026-04-21.tsv"),
            ("por", "Português", TRANSLATION_BASE_PATH / "Satzpaare Esperanto-Portugiesisch - 2026-07-17.tsv"),
            ("eng", "English", TRANSLATION_BASE_PATH / "Satzpaare Esperanto-Englisch - 2026-07-18.tsv")
        ]:
            print("Loading translations...", end="")
            translations = read_translations(translation_path)
            print("Done")

            translation_length_before = len(translations)
            translations = translations[translations["sentence_id"].astype(str).isin(sentence_ids)]
            print(f"Removed {translation_length_before - len(translations)} sentences without valid sentence IDs")

            seen_translation_ids = set()
            for row in tqdm(
                    translations.itertuples(), total=len(translations), desc=f"Adding translations for '{lang}'"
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

            session.add(SupportedLanguage(id=lang, name=translation_name))
            session.commit()


if __name__ == '__main__':
    main()
