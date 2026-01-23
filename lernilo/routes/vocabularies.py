import random
import uuid

from fastapi import APIRouter, Depends, Query

from lernilo.models import VocabularyCreate, VocabularyPublic, VocabularyUpdate, VocabularyListCreate, \
    VocabularyListPublic, \
    VocabularyListUpdate
from lernilo.vocabularies import list_all_vocabularies, get_existing_vocab_list, VocabDep, update_vocabulary, \
    create_vocabulary, validate_vocabulary_list_owner, validate_vocabulary_owner, delete_vocabulary, \
    list_all_vocabulary_lists, create_vocabulary_list, VocabListDep, update_vocabulary_list, delete_vocabulary_list
from lernilo.vocabularies.practice import get_practice, validate
from lernilo.vocabularies.practice.models import ALL_PRACTICE_TYPES_UNION
from .deps import SessionDep, get_current_user, CurrentUser

router = APIRouter(tags=["vocabularies"], dependencies=[Depends(get_current_user)])


@router.get("/vocabs")
def get_vocabs(session: SessionDep, user: CurrentUser, offset: int = 0, limit: int = Query(100, le=1000),
               list_id: uuid.UUID | None = None):
    if list_id is not None:
        validate_vocabulary_list_owner(
            get_existing_vocab_list(session, list_id),
            user
        )

    return list_all_vocabularies(session, offset, limit, list_id)


@router.post("/vocabs")
def create_vocab(session: SessionDep, vocab_create: VocabularyCreate, user: CurrentUser):
    validate_vocabulary_list_owner(
        get_existing_vocab_list(session, vocab_create.list_id),
        user
    )

    return create_vocabulary(session, vocab_create)


@router.get("/vocabs/{vocab_id}", response_model=VocabularyPublic)
def get_vocab_detail(vocab: VocabDep, user: CurrentUser):
    validate_vocabulary_owner(vocab, user)

    return vocab


@router.patch("/vocabs/{vocab_id}", response_model=VocabularyPublic)
def update_vocab(session: SessionDep, vocab: VocabDep, update: VocabularyUpdate, user: CurrentUser):
    validate_vocabulary_owner(vocab, user)
    if update.list_id is not None:
        validate_vocabulary_list_owner(
            get_existing_vocab_list(session, update.list_id),
            user
        )

    return update_vocabulary(session, vocab, update)


@router.delete("/vocabs/{vocab_id}")
def delete_vocab(session: SessionDep, vocab: VocabDep, user: CurrentUser):
    validate_vocabulary_owner(vocab, user)

    return delete_vocabulary(session, vocab)


lists_router = APIRouter(tags=["lists"], dependencies=[Depends(get_current_user)])


@lists_router.get("/lists")
def get_all_lists(session: SessionDep, user: CurrentUser, offset: int = 0, limit: int = Query(100, le=1000)):
    return list_all_vocabulary_lists(session, offset, limit, user)


@lists_router.post("/lists")
def create_new_list(session: SessionDep, list_create: VocabularyListCreate, user: CurrentUser):
    return create_vocabulary_list(session, list_create, str(user.id))


@lists_router.get("/lists/{list_id}", response_model=VocabularyListPublic)
def get_list_detail(vocab_list: VocabListDep, user: CurrentUser):
    validate_vocabulary_list_owner(vocab_list, user)

    return vocab_list


@lists_router.patch("/lists/{list_id}")
def update_list(session: SessionDep, vocab_list: VocabListDep, update: VocabularyListUpdate, user: CurrentUser):
    validate_vocabulary_list_owner(vocab_list, user)
    return update_vocabulary_list(session, vocab_list, update)


@lists_router.delete("/lists/{list_id}")
def delete_list(session: SessionDep, vocab_list: VocabListDep, user: CurrentUser):
    validate_vocabulary_list_owner(vocab_list, user)
    return delete_vocabulary_list(session, vocab_list)


practice_router = APIRouter(tags=["practice"], dependencies=[Depends(get_current_user)])


@practice_router.get("/practice", response_model=list[ALL_PRACTICE_TYPES_UNION])
def get_practice_api(session: SessionDep, user: CurrentUser, vocab_list_id: uuid.UUID):
    vocab_list = get_existing_vocab_list(session, vocab_list_id)
    validate_vocabulary_list_owner(vocab_list, user)

    vocabularies_public = list_all_vocabularies(session, 0, 1000, vocab_list.id)
    vocab_count = vocabularies_public.count
    vocabs = vocabularies_public.vocabularies
    return get_practice(
        random.sample(vocabs, k=min(vocab_count, 30)),
        vocabs
    )


@practice_router.post("/practice/check")
def check_answer(answer: str | dict | int, practice_type: ALL_PRACTICE_TYPES_UNION):
    return validate(practice_type, answer)
