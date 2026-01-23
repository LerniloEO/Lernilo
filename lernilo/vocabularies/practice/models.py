import random
from enum import Enum
from typing import Any, Literal, Union, Annotated, Self

from pydantic import BaseModel, TypeAdapter, Field

from ...models import Vocabulary


class Rating(Enum):
    Incorrect = 0
    PartiallyCorrect = 1
    Correct = 2


class PracticeType(BaseModel):
    @classmethod
    def from_vocabulary(cls, vocabulary: Vocabulary, all_vocabularies: list[Vocabulary]) -> Self:
        """Creates a new instance from vocabulary"""
        pass

    def validate_user_answer(self, answer: Any) -> tuple[Rating, Any]:
        """
        Validates the user's answer

        Returns:
            the rating and the correct answer (type depending on PracticeType)
        """
        pass


class MultipleChoice(PracticeType):
    type: Literal["multiple_choice"] = "multiple_choice"
    options: list[str]
    correct_index: int
    title: str

    @classmethod
    def from_vocabulary(cls, vocabulary: Vocabulary, all_vocabularies: list[Vocabulary]) -> Self:
        correct = vocabulary.source
        candidates = {v.source for v in all_vocabularies}
        candidates.remove(correct)

        options: list[str] = random.sample(tuple(candidates), k=3) + [correct]
        random.shuffle(options)
        correct_index = options.index(correct)
        return cls(options=options, correct_index=correct_index, title=vocabulary.translation)

    def validate_user_answer(self, answer: int) -> tuple[Rating, int]:
        return Rating.Correct if answer == self.correct_index else Rating.Incorrect, self.correct_index


ALL_PRACTICE_TYPES_UNION = Annotated[Union[MultipleChoice], Field(discriminator="type")]
ALL_PRACTICE_TYPES = TypeAdapter(ALL_PRACTICE_TYPES_UNION)
