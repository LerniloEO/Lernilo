from collections.abc import Iterable
from itertools import chain

from disvortilo import WordPart, split_sentence, Disvortilo, rank
from sqlmodel import Session, select

from .models import DictionaryEntry


def _load_dictionary_entries(session: Session, words: Iterable[str], lang: str) -> list[DictionaryEntry]:
    return session.exec(  # type: ignore
        select(DictionaryEntry)
        .where(DictionaryEntry.word.in_(words), DictionaryEntry.lang == lang)
    ).all()


def _get_roots(parsed):
    for i, (part, word_part) in enumerate(parsed):
        if word_part & (WordPart.ROOT | WordPart.FULL_WORD | WordPart.NAME):
            yield part
        if word_part & WordPart.CORRELATIVE_START and len(parsed) > i:
            next_part, next_word_part = parsed[i + 1]
            if next_word_part & WordPart.CORRELATIVE_END:
                yield part + next_part


def _get_matching_end_order(end):
    default = ("",)  # Try words without an end first (e.g. min -> mi)
    default_o = ("o", "on", "oj")  # Do not use ojn since it is not used
    default_a = ("a", "aj")  # Do not use an and ajn since it is not used
    default_e = ("e", "en")
    default_i = ("i",)  # Do not use as, os, is, us and u since it is not used

    match end:
        case "o" | "on" | "oj" | "ojn":
            return *default, *default_o, *default_i, *default_a, *default_e
        case "a" | "an" | "aj" | "ajn":
            return *default, *default_a, *default_e, *default_o, *default_i
        case "e" | "en":
            return *default, *default_e, *default_a, *default_i, *default_o
        case "i" | "as" | "os" | "is" | "us" | "u":
            return *default, *default_i, *default_o, *default_a, *default_e
        case _:
            return *default, *default_o, *default_i, *default_a, *default_e


def _sort_candidates(candidates):
    candidate_words_unordered_raw = [(candidate.word, candidate) for candidate in candidates]
    candidate_words_unordered_multiple = {}
    for word, candidate in candidate_words_unordered_raw:
        candidate_words_unordered_multiple.setdefault(word, []).append(candidate)

    return {
        word: min(candidates, key=lambda x: len(x.translation))
        for word, candidates in candidate_words_unordered_multiple.items()
    }


def get_dictionary_entries(session: Session, word: str, lang: str) -> list[DictionaryEntry]:
    words = split_sentence(word.lower())
    if len(words) != 1:
        return []
    word = words[0]

    # 1. check if the word has a direct translation
    if translations := _load_dictionary_entries(session, [word], lang):
        return [min(translations, key=lambda x: len(x.translation))]

    parsed = rank(Disvortilo().parse_detailed(word), n=1)
    if not parsed:
        return []

    parsed = parsed[0]
    roots = tuple(_get_roots(parsed))
    result_translations = []

    if parsed[-1][1] & WordPart.POS:
        last_pos = parsed[-1][0]

        # 2. check if the main part of the word (except the last POS) has a translation
        root = word.removesuffix(last_pos)
        candidate_words = [root + ending for ending in _get_matching_end_order(last_pos)]
        if candidates := _load_dictionary_entries(session, candidate_words, lang):
            candidate_words_unordered = _sort_candidates(candidates)
            return [next(
                candidate_words_unordered[candidate]
                for candidate in candidate_words
                if candidate in candidate_words_unordered
            )]

        # 3. look for translations for all roots
        candidate_words = {
            root: [
                root + ending
                for ending in _get_matching_end_order(last_pos)
            ] for root in roots
        }
        if candidates := _load_dictionary_entries(session, chain.from_iterable(candidate_words.values()), lang):
            candidate_words_unordered = _sort_candidates(candidates)

            for root in roots:
                result_translations.append(next(
                    candidate_words_unordered[candidate]
                    for candidate in candidate_words[root]
                    if candidate in candidate_words_unordered
                ))

    return result_translations
