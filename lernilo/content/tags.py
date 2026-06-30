from disvortilo import WordPart, Disvortilo, split_sentence

_MORPHEME_TO_TAG = {
    WordPart.PREFIX: "prefix:",
    WordPart.SUFFIX: "suffix:",
    WordPart.ROOT: "root:",
    WordPart.FULL_WORD: "full_word:",
    WordPart.POS: "pos:",
    WordPart.CORRELATIVE_START: "correlative_start:",
    WordPart.CORRELATIVE_END: "correlative_end:",
    WordPart.NAME: "name:"  # TODO: remove names?
}


def morpheme_to_tag(morpheme: WordPart):
    return _MORPHEME_TO_TAG.get(morpheme, None)


class UnparsableError(Exception):
    pass


def get_tags_from_words(words: list[str], raise_error: bool = True, fallback=None):
    disvortilo = Disvortilo()

    tags = set()
    for word in words:
        options = disvortilo.parse_detailed(word)
        if not options:
            if raise_error:
                raise UnparsableError(f"Failed to parse word {word}")
            if fallback is not None:
                return fallback

        for part, morpheme in min(options, key=len):
            tag_start = morpheme_to_tag(morpheme)
            if tag_start:
                tags.add(tag_start + part)

    return tags


def get_tags_from_sentence(sentence: str, raise_error: bool = True, fallback=None):
    return get_tags_from_words(split_sentence(sentence.lower()), raise_error, fallback)
