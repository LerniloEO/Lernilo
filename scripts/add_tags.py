from functools import partial
from pathlib import Path

import pandas as pd
from disvortilo import _ESPERANTO_SPLIT_WORDS

from lernilo.content.tags import get_tags_from_words


def _load_raw_sentences() -> pd.DataFrame:
    sentences = pd.read_csv(
        Path(__file__).parent / "resources/epo_sentences_detailed.tsv",
        sep="\t", quoting=3, encoding="utf-8",
        usecols=[0, 2]
    )
    sentences.columns = ["id", "sentence"]
    return sentences


_TAGGED_SENTENCE_PATH = Path(__file__).parent / "resources/sentences_tagged.csv"


def apply_tags(print_stats=False):
    sentences = _load_raw_sentences()
    sentences["tags"] = (
        sentences["sentence"]
        .str.lower()
        .str.findall(_ESPERANTO_SPLIT_WORDS)
        .apply(partial(get_tags_from_words, raise_error=False, fallback="error"))
    )

    len_before = len(sentences)
    sentences = sentences[~sentences["tags"].eq("error")]

    if print_stats:
        len_after = len(sentences)
        print(
            f"Discarded {len_before - len_after} out of {len_before} sentences "
            f"({(len_before - len_after) / len_before * 100:.2f}%)"
        )

    sentences["tags"] = sentences["tags"].str.join(", ")
    sentences.to_csv(_TAGGED_SENTENCE_PATH, index=False)


def load_tagged_sentences():
    sentences = pd.read_csv(_TAGGED_SENTENCE_PATH)
    sentences["tags"] = sentences["tags"].str.split(", ").apply(set)
    return sentences


if __name__ == '__main__':
    apply_tags(print_stats=True)

# TODO: lists of not working words:
#  ŝike is split into ŝi + ke -> when two options available, keep the one with the biggest length difference,
#   additionally there is currently only one parsing option for it.
