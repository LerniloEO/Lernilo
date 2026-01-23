from typing import Any

from .models import MultipleChoice, Rating, ALL_PRACTICE_TYPES
from ...models import Vocabulary


def get_practice(practice_vocabs: list[Vocabulary], all_vocabs: list[Vocabulary]):
    # TODO: does a generator with both input and output makes sense here? The output is the next practice type
    #  and the input the user's answer. This includes a Websocket which would be good for speed to.

    practice = []
    for vocab in practice_vocabs:
        practice.append(MultipleChoice.from_vocabulary(vocab, all_vocabs))

    return practice


def validate(practice_type_raw: dict, answer: Any) -> Rating:
    return ALL_PRACTICE_TYPES.validate_python(practice_type_raw).validate_user_answer(answer)
