from functools import partial
from pathlib import Path

from disvortilo import _ESPERANTO_SPLIT_WORDS

from lernilo.content.tags import get_tags_from_words

_TAGGED_SENTENCE_PATH = Path(__file__).parent / "resources/sentences_tagged.csv"


def apply_tags(sentences, print_stats=False):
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

    return sentences
