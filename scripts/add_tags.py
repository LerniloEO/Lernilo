from functools import partial
from pathlib import Path

import pandas as pd
from disvortilo import WordPart, Disvortilo, _ESPERANTO_SPLIT_WORDS


def _load_raw_sentences() -> pd.DataFrame:
    sentences = pd.read_csv(
        Path(__file__).parent / "resources/epo_sentences_detailed.tsv",
        sep="\t", quoting=3, encoding="utf-8",
        usecols=[0, 2]
    )
    sentences.columns = ["id", "sentence"]
    return sentences


_MORPHEME_TO_TAG = {
    WordPart.PREFIX: "prefix:",
    WordPart.SUFFIX: "suffix:",
    WordPart.ROOT: "root:",
    WordPart.FULL_WORD: "full_word:",
    WordPart.POS: "pos:",
    WordPart.CORRELATIVE_START: "correlative_start:",
    WordPart.CORRELATIVE_END: "correlative_end:"
}


def morpheme_to_tag(morpheme: WordPart):
    return _MORPHEME_TO_TAG.get(morpheme, None)


class UnparsableError(Exception):
    pass


_TAGGED_SENTENCE_PATH = Path(__file__).parent / "resources/sentences_tagged.csv"


def get_tags(words: list[str], raise_error: bool = True, fallback=None):
    disvortilo = Disvortilo()

    tags = set()
    for word in words:
        options = disvortilo.parse_detailed(word)
        if not options:
            if raise_error:
                raise UnparsableError(f"Failed to parse word {word}")
            if fallback is not None:
                return fallback
            continue

        # TODO: add support for multiple parsing options
        for part, morpheme in min(options, key=len):
            tag_start = morpheme_to_tag(morpheme)
            if tag_start is not None:
                tags.add(tag_start + part)

    if not tags and fallback is not None:
        return fallback

    return tags


def apply_tags(print_stats=False):
    sentences = _load_raw_sentences()
    sentences["tags"] = (
        sentences["sentence"]
        .str.lower()
        .str.findall(_ESPERANTO_SPLIT_WORDS)
        .apply(partial(get_tags, raise_error=False, fallback="error"))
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
