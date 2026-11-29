from functools import partial
from pathlib import Path

from disvortilo import _ESPERANTO_SPLIT_WORDS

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


from disvortilo import WordPart, Disvortilo, split_sentence, rank

_MORPHEME_TO_TAG = {
    WordPart.PREFIX: "prefix:",
    WordPart.SUFFIX: "suffix:",
    WordPart.ROOT: "root:",
    WordPart.FULL_WORD: "full_word:",
    WordPart.POS: "pos:",
    WordPart.CORRELATIVE_START: "correlative_start:",
    WordPart.CORRELATIVE_END: "correlative_end:",
}  # Do not include numbers (digits) and names, since both of them are not unique to a language


def morpheme_to_tag(morpheme: WordPart):
    if morpheme & (WordPart.PREFIX | WordPart.SUFFIX | WordPart.ROOT):
        return "root:"

    return _MORPHEME_TO_TAG.get(morpheme, None)


class UnparsableError(Exception):
    pass


def get_tags_from_words(words: list[str], raise_error: bool = True, fallback=None):
    disvortilo = Disvortilo()

    tags = set()
    for word in words:
        try:
            options = rank(disvortilo.parse_detailed(word), n=1)[0]
        except IndexError:
            if raise_error:
                raise UnparsableError(f"Failed to parse word {word}")
            if fallback is not None:
                return fallback
            continue

        for part, morpheme in options:
            tag_start = morpheme_to_tag(morpheme)
            if tag_start is not None:
                tags.add(tag_start + part)

    if not tags and fallback is not None:
        return fallback

    return tags


def get_tags_from_sentence(sentence: str, raise_error: bool = True, fallback=None):
    return get_tags_from_words(split_sentence(sentence.lower()), raise_error, fallback)
