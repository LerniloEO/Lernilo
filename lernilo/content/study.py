import random

from fsrs import Rating
from sqlalchemy import func
from sqlmodel import Session, select

from .models import Question, Translation, get_translation
from .polyfsrs import LerniloPolyFSRS
from ..db import engine
from ..models import User

SENTENCES_PER_LESSON = 10
OPTIONS_PER_SENTENCE = 4


def practice(session: Session, user: User):
    poly_fsrs = LerniloPolyFSRS(user.id, engine)

    num_sentences = min(poly_fsrs.num_options, SENTENCES_PER_LESSON)

    for i, sentence in enumerate(poly_fsrs.get_next_best(n=num_sentences)):
        translation = get_translation(session, sentence, user.lang)
        if translation is not None:
            options = session.exec(
                select(Translation)
                .where(Translation.id != translation.id, Translation.lang == user.lang)
                .order_by(func.random())
                .limit(OPTIONS_PER_SENTENCE)
            ).all()
            options = [option.content for option in options] + [translation.content]

            random.shuffle(options)
            correct_index = options.index(translation.content)

            print(options, correct_index)
        else:
            options = ["✓", " ", " ", " "]
            correct_index = 0

        question = Question(question=sentence.content, options=options, correct=correct_index)
        answer = yield (i, num_sentences), question

        is_correct = question.is_correct(answer)

        yield is_correct

        poly_fsrs.poly_review(sentence, Rating.Easy if is_correct else Rating.Again)
