from collections import defaultdict
from typing import Iterator


def calc_tag_order(
        sentence_tags_list: list[frozenset[str]],
) -> Iterator[str]:
    """Yield a greedy tag order.

    Args:
        sentence_tags_list: list of frozensets of tags required per sentence.
    """
    all_tags = set()
    for tags in sentence_tags_list:
        all_tags.update(tags)

    # Map tag -> sentences indices
    tag_to_sentences = defaultdict(set)
    for i, tags in enumerate(sentence_tags_list):
        for tag in tags:
            tag_to_sentences[tag].add(i)

    # Mutable remaining tags per sentence
    remaining_tags_per_sentence: list[set[str]] = [set(tags) for tags in sentence_tags_list]

    # All indexes of not yet buildable sentences
    not_buildable = set(range(len(sentence_tags_list)))

    remaining_tags = set(all_tags)

    i = 0
    while remaining_tags:
        best_tag: str | None = None
        best_immediate = -1
        best_affected = -1

        for tag in remaining_tags:
            immediate = 0
            affected = 0
            for idx in tag_to_sentences[tag]:
                if idx in not_buildable:
                    remaining = remaining_tags_per_sentence[idx]
                    if remaining == {tag}:
                        immediate += 1
                    elif tag in remaining and len(remaining) > 1:
                        affected += 1

            # Prefer tags with higher affected
            if ((immediate > 1 or (i > 10 and tag.startswith("correlative")))  # Temporary solution
                    and (affected, immediate) > (best_affected, best_immediate)):
                best_immediate = immediate
                best_affected = affected
                best_tag = tag

        if best_tag is None:
            # No tag helps any remaining sentence; yield the rest in any order.
            for tag in sorted(remaining_tags):
                yield tag
            break

        yield best_tag
        remaining_tags.remove(best_tag)

        newly_buildable = []
        for idx in tag_to_sentences[best_tag]:
            if idx in not_buildable:
                remaining_tags_per_sentence[idx].discard(best_tag)
                if not remaining_tags_per_sentence[idx]:
                    newly_buildable.append(idx)

        for idx in newly_buildable:
            not_buildable.remove(idx)

        i += 1
