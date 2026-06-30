import itertools
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlmodel import Session
from tqdm import tqdm

from lernilo.content.models import Sentence
from scripts.tag_order import calc_tag_order

NEW_TAGS_PER_UNIT = 5


def load_tagged_sentences():
    sentences = pd.read_csv(Path(__file__).parent / "resources/sentences_tagged.csv")
    sentences["tags"] = sentences["tags"].str.split(", ").apply(set)
    return sentences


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
    from lernilo.content.models import Unit as UnitDB

    print("Starting...")

    tagged_sentences = load_tagged_sentences()

    tag_count = len(set().union(*tagged_sentences["tags"].to_list()))
    total_units = tag_count // NEW_TAGS_PER_UNIT + (1 if tag_count % NEW_TAGS_PER_UNIT != 0 else 0)

    units = []

    with Session(engine) as session:
        for i, unit in tqdm(enumerate(generate_units(tagged_sentences)), total=total_units):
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

        for i, (id_, sentence, tags) in tqdm(tagged_sentences.iterrows(), total=len(tagged_sentences)):
            introduced_in = sentence_to_unit_id.get(str(id_))
            sentences.append(
                Sentence(id=str(id_), content=sentence, introduced_in=introduced_in)
            )

        session.add_all(sentences)
        session.commit()


if __name__ == '__main__':
    main()
