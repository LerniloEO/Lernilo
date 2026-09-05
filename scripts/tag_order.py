from collections import defaultdict
from typing import Iterator

CORRELATIVES_ALLOWED_STEP = 10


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

    tags_by_num_sentences = defaultdict(set)
    for tag, sentences in tag_to_sentences.items():
        tags_by_num_sentences[len(sentences)].add(tag)

    yielded_tags = 0
    pending_tags = []

    for _, tags in sorted(tags_by_num_sentences.items(), reverse=True):
        for tag in tags:
            if yielded_tags < CORRELATIVES_ALLOWED_STEP and tag.startswith("correlative"):
                pending_tags.append(tag)
                continue

            yield tag
            yielded_tags += 1

            if yielded_tags >= CORRELATIVES_ALLOWED_STEP:
                yield from pending_tags
                yielded_tags += len(pending_tags)
                pending_tags.clear()
