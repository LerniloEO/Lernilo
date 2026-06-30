import uuid
from typing import Annotated

from fastapi import HTTPException, Path, Depends

from .crud import get_vocabulary_list_by_id, get_vocab_by_id
from ..models import Vocabulary, VocabularyList
from ..routes.deps import SessionDep


def validate_vocab_list_exists(vocab_list):
    if vocab_list is None:
        raise HTTPException(status_code=404, detail="Vocab list not found")
    return vocab_list


def validate_vocab_exists(vocab):
    if vocab is None:
        raise HTTPException(status_code=404, detail="Vocab not found")
    return vocab


def get_existing_vocab(session: SessionDep, vocab_id: uuid.UUID = Path()) -> Vocabulary:
    vocab = get_vocab_by_id(session, vocab_id)
    validate_vocab_exists(vocab)
    return vocab


def get_existing_vocab_list(session: SessionDep, list_id: uuid.UUID = Path()) -> VocabularyList:
    vocab_list = get_vocabulary_list_by_id(session, list_id)
    validate_vocab_list_exists(vocab_list)
    return vocab_list


VocabListDep = Annotated[VocabularyList, Depends(get_existing_vocab_list)]
VocabDep = Annotated[Vocabulary, Depends(get_existing_vocab)]
