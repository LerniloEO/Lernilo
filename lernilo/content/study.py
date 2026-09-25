import random
from collections import defaultdict

from disvortilo import split_sentence, split_sentence_detailed
from fsrs import Rating
from sqlalchemy import func
from sqlmodel import Session, select

from .models import MultipleChoiceQuestion, Translation, get_translation, QuestionType, WordMissingQuestion, \
    ContentInformation
from .polyfsrs import LerniloPolyFSRS
from .tags import get_tags_from_words
from ..db import engine
from ..models import User

SENTENCES_PER_LESSON = 10
OPTIONS_PER_SENTENCE = 4


def get_random_translations(session: Session, n: int, lang, invalid_id) -> list[Translation]:
    return list(
        session.exec(
            select(Translation)
            .where(Translation.id != invalid_id, Translation.lang == lang)
            .order_by(func.random())
            .limit(n)
        ).all()
    )


def split_sentence_at_word(sentence, split_word):
    words = defaultdict(lambda: set())
    for word, start, end in split_sentence_detailed(sentence):
        words[word].add((start, end))

    start, end = random.choice(tuple(words[split_word]))
    before, after = sentence[:start], sentence[end:]

    return before, after


QUESTION_TYPE_WEIGHTS = {
    QuestionType.MULTIPLE_CHOICE: 1,
    QuestionType.WORD_MISSING: 2,
}


def random_question_types():
    while True:
        yield random.choices(
            list(QUESTION_TYPE_WEIGHTS.keys()),
            list(QUESTION_TYPE_WEIGHTS.values()),
        )[0]


def practice(session: Session, user: User):
    poly_fsrs = LerniloPolyFSRS(user.id, engine)

    num_sentences = min(poly_fsrs.num_options, SENTENCES_PER_LESSON)

    for i, (sentence, question_type) in enumerate(
            zip(poly_fsrs.get_next_best(n=num_sentences), random_question_types())):
        translation = get_translation(session, sentence, user.lang)

        if translation is None:
            # If there is no translation (invalid state), skip it and rate it as "easy". This prevents the user from
            # getting stuck in a loop, where sentences without translations cannot be practiced, which would prevent
            # course progress.
            # TODO: add dummy question type to instantly switch to the next question to not confuse the client when
            #  skipping a question_id
            poly_fsrs.poly_review(sentence, Rating.Easy)
            continue

        match question_type:
            case QuestionType.MULTIPLE_CHOICE:
                options = get_random_translations(session, OPTIONS_PER_SENTENCE, user.lang, translation.id)
                options.append(translation)

                random.shuffle(options)
                correct_index = options.index(translation)

                question = MultipleChoiceQuestion(
                    question=sentence.content,
                    options=[option.content for option in options],
                    correct=correct_index,
                    content_information=ContentInformation(
                        sentence_ids=[sentence.id],
                        translation_ids=[option.id for option in options]
                    )
                )

            case QuestionType.WORD_MISSING:
                weakest_tag = poly_fsrs.weakest_tag(sentence)
                weakest_words = set()

                for word in split_sentence(sentence.content):
                    tags = get_tags_from_words([word.lower()])
                    if weakest_tag in tags:
                        weakest_words.add(word)

                split_word = random.choice(tuple(weakest_words))

                question = WordMissingQuestion(
                    question=translation.content,
                    text_parts=list(split_sentence_at_word(sentence.content, split_word)),
                    correct=split_word,
                    capitalized=split_word[0].isupper(),
                    content_information=ContentInformation(
                        sentence_ids=[sentence.id],
                        translation_ids=[translation.id]
                    )
                )

            case _:
                raise ValueError(f"Invalid question type: {question_type}")

        print(question)
        answer = yield (i, num_sentences), question

        is_correct = question.is_correct(answer)
        yield is_correct, question.correct

        poly_fsrs.poly_review(sentence, Rating.Easy if is_correct else Rating.Again)
