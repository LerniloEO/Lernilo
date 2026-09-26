from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import count

import pandas as pd

from scripts.tag_order import calc_tag_order
from scripts.unit_order_optimizer import select_best_tags

NEW_TAGS_PER_UNIT = 10


@dataclass
class Unit:
    tags: Iterable[str]
    sentences: Iterable[str]


@dataclass
class UnitGenerationState:
    known_tags: set[str]
    ordered_tags: list[str]
    buildable_sentence_ids: set[str]
    missing_tag_count_by_sentence: dict[str, int]

    tag_to_sentence_ids: dict[str, set[str]]
    sentence_tags_by_id: dict[str, set[str]]


def get_new_buildable_sentences(state: UnitGenerationState, tags: set[str]) -> set[str]:
    new_buildable_sentence_ids = set()

    for tag in tags:
        for sentence_id in state.tag_to_sentence_ids.get(tag, ()):
            if sentence_id in state.buildable_sentence_ids:
                continue

            state.missing_tag_count_by_sentence[sentence_id] -= 1
            if state.missing_tag_count_by_sentence[sentence_id] == 0:
                state.buildable_sentence_ids.add(sentence_id)
                new_buildable_sentence_ids.add(sentence_id)

    return new_buildable_sentence_ids


class TagSelectionError(Exception):
    pass


class Strategy:
    def __init__(self):
        pass

    def __call__(self, state: UnitGenerationState) -> tuple[set[str], set[str]]:
        pass


class OptimizerStrategy(Strategy):
    def __call__(self, state: UnitGenerationState) -> tuple[set[str], set[str]]:
        try:
            selected_tags, new_sentences = select_best_tags(
                state.sentence_tags_by_id,
                state.known_tags,
                min(NEW_TAGS_PER_UNIT, len(state.ordered_tags)),
                10
            )
        except RuntimeError:
            raise TagSelectionError("Failed to get new tags")

        new_buildable_sentence_ids = get_new_buildable_sentences(state, selected_tags)
        assert new_buildable_sentence_ids == new_sentences

        state.known_tags.update(selected_tags)

        return selected_tags, new_sentences


class GreedyGroupsStrategy(Strategy):
    def __init__(self, n: int = 1, exact: bool = False):
        super().__init__()

        self.n = n
        self.exact = exact

    def __call__(self, state: UnitGenerationState) -> tuple[set[str], set[str]]:
        selected_tags: set[str] = set()
        new_buildable_sentence_ids: set[str] = set()
        candidate_state = UnitGenerationState(
            known_tags=state.known_tags.copy(),
            ordered_tags=state.ordered_tags,
            buildable_sentence_ids=state.buildable_sentence_ids.copy(),
            missing_tag_count_by_sentence=state.missing_tag_count_by_sentence.copy(),
            tag_to_sentence_ids=state.tag_to_sentence_ids,
            sentence_tags_by_id=state.sentence_tags_by_id
        )

        while len(selected_tags) < min(NEW_TAGS_PER_UNIT, len(state.ordered_tags)):
            num_tags = NEW_TAGS_PER_UNIT - len(selected_tags)
            n = min(self.n, len(state.ordered_tags), num_tags)
            num_groups = num_tags // n

            best_tags: Counter[frozenset[str]] = Counter()

            for sentence_id, missing_tag_count in candidate_state.missing_tag_count_by_sentence.items():
                if (not (0 < missing_tag_count <= n) and not self.exact) or (self.exact and missing_tag_count != n):
                    continue

                remaining_tags = (
                        candidate_state.sentence_tags_by_id[sentence_id]
                        - candidate_state.known_tags
                )
                best_tags[frozenset(remaining_tags)] += 1

            del best_tags[frozenset()]

            if not best_tags:
                raise TagSelectionError("No more tags to select from")

            tags_to_add = {tag for tags, _ in best_tags.most_common(num_groups) for tag in tags}
            selected_tags.update(tags_to_add)
            candidate_state.known_tags.update(tags_to_add)
            new_buildable_sentence_ids.update(get_new_buildable_sentences(candidate_state, tags_to_add))

        state.known_tags = candidate_state.known_tags
        state.buildable_sentence_ids = candidate_state.buildable_sentence_ids
        state.missing_tag_count_by_sentence = candidate_state.missing_tag_count_by_sentence
        return selected_tags, new_buildable_sentence_ids


@dataclass
class Strategies:
    main: Iterable[Strategy]
    extra: dict[int, Strategy]  # Use this Strategy every n units

    def current(self, i: int):
        strategies = []
        for n, strategy in self.extra.items():
            if i % n == 0:
                strategies.append(strategy)

        return strategies + list(self.main)  # Append main since it has the lowest priority


DEFAULT_STRATEGIES = Strategies(
    main=(GreedyGroupsStrategy(2), OptimizerStrategy()),
    extra={10: OptimizerStrategy()}
    # Use an optimizer every 10 units to select tags that only come together (correlatives)
)


class UnitGenerator:
    def __init__(self, sentences: pd.DataFrame, strategies: Strategies = DEFAULT_STRATEGIES):
        sentence_tag_list = sentences["tags"].to_list()
        sentence_ids = sentences["sentence_id"].to_list()
        self.sentence_tags_by_id = dict(zip(sentence_ids, sentence_tag_list))

        self.tag_to_sentence_ids: dict[str, set[str]] = {}
        for sentence_id, tags in self.sentence_tags_by_id.items():
            for tag in tags:
                if tag not in self.tag_to_sentence_ids:
                    self.tag_to_sentence_ids[tag] = set()
                self.tag_to_sentence_ids[tag].add(sentence_id)

        self.ordered_tags = list(calc_tag_order(sentence_tag_list))
        self.strategies = strategies

    def __iter__(self):
        state = UnitGenerationState(
            known_tags=set(),
            ordered_tags=self.ordered_tags,
            buildable_sentence_ids=set(),
            missing_tag_count_by_sentence={
                sentence_id: len(tags)
                for sentence_id, tags in self.sentence_tags_by_id.items()
            },
            tag_to_sentence_ids=self.tag_to_sentence_ids,
            sentence_tags_by_id=self.sentence_tags_by_id
        )

        for i in count():
            errors = []

            for strategy in self.strategies.current(i):
                try:
                    tags, sentences = strategy(state)
                except TagSelectionError as e:
                    errors.append(e)
                    continue

                if not tags and state.ordered_tags:
                    errors.append(TagSelectionError("Failed to get new tags"))
                    continue

                for tag in tags:
                    state.ordered_tags.remove(tag)

                yield Unit(tags=tags, sentences=sentences)
                if not state.ordered_tags:
                    return
                break
            else:
                raise ExceptionGroup("Failed to generate unit", errors)
