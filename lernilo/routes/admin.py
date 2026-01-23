import uuid

from fastapi import APIRouter, Depends, Query

from lernilo.models import UserCreate, UsersPublic, UserUpdate, User, UserPublic, VocabularyCreate, VocabularyPublic, \
    VocabularyUpdate, VocabularyListUpdate, VocabularyListPublic, VocabularyListCreate
from lernilo.user_manager import get_user_by_email, create_user, get_users, update_user, \
    validate_user_not_exist, delete_user, get_user_by_id, validate_user_exist
from lernilo.vocabularies import list_all_vocabularies, VocabDep, delete_vocabulary, update_vocabulary, \
    create_vocabulary, \
    delete_vocabulary_list, VocabListDep, update_vocabulary_list, create_vocabulary_list, list_all_vocabulary_lists
from .deps import get_current_active_superuser, SessionDep, UserDep, get_existing_user, TokenDep, get_current_user

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_active_superuser)]
)


# Users

@router.post("/register", response_model=UserPublic)
def register(session: SessionDep, user_create: UserCreate):
    validate_user_not_exist(get_user_by_email(session, user_create.email))

    return create_user(session, user_create)


@router.get("/users", response_model=UsersPublic)
def read_users(session: SessionDep, offset: int = 0, limit: int = Query(100, le=1000), email: str | None = None):
    return get_users(session, offset, limit, email)


@router.get("/users/{user_id}", response_model=UserPublic)
def get_user_data(user: UserDep) -> User:
    return user


@router.patch("/users/{user_id}", response_model=UserPublic)
def user_update(session: SessionDep, user: UserDep, user_update_dict: UserUpdate) -> User:
    return update_user(session, user, user_update_dict)


@router.delete("/users/{user_id}")
def user_delete(session: SessionDep, user: UserDep):
    return delete_user(session, user)


# Vocabs

vocab_router = APIRouter(
    tags=["admin-vocabularies"]
)


@vocab_router.get("/vocabs")
def get_vocabs(session: SessionDep, offset: int = 0, limit: int = Query(100, le=1000), list_id: str | None = None):
    return list_all_vocabularies(session, offset, limit, list_id)


@vocab_router.post("/vocabs")
def create_new_vocab(session: SessionDep, vocab_create: VocabularyCreate):
    return create_vocabulary(session, vocab_create)


@vocab_router.get("/vocabs/{vocab_id}", response_model=VocabularyPublic)
def get_vocab_detail(vocab: VocabDep):
    return vocab


@vocab_router.patch("/vocabs/{vocab_id}", response_model=VocabularyPublic)
def update_vocab(session: SessionDep, vocab: VocabDep, update: VocabularyUpdate):
    return update_vocabulary(session, vocab, update)


@vocab_router.delete("/vocabs/{vocab_id}")
def delete_vocab(session: SessionDep, vocab: VocabDep):
    return delete_vocabulary(session, vocab)


router.include_router(vocab_router)

# Vocab Lists

list_router = APIRouter(tags=["admin-lists"])


@list_router.get("/lists")
def get_all_lists(session: SessionDep, offset: int = 0, limit: int = Query(100, le=1000),
                  user: uuid.UUID | None = None):
    return list_all_vocabulary_lists(
        session, offset, limit,
        get_existing_user(session, user) if user is not None else None
    )


@list_router.post("/lists")
def create_new_list(session: SessionDep, list_create: VocabularyListCreate, token: TokenDep,
                    user_id: uuid.UUID | None = None):
    if user_id is None:
        user = get_current_user(session, token)
    else:
        user = get_user_by_id(session, user_id)
        validate_user_exist(user)
    return create_vocabulary_list(session, list_create, str(user.id))


@list_router.get("/lists/{list_id}", response_model=VocabularyListPublic)
def get_list_detail(vocab_list: VocabListDep):
    return vocab_list


@list_router.patch("/lists/{list_id}")
def update_list(session: SessionDep, vocab_list: VocabListDep, update: VocabularyListUpdate):
    return update_vocabulary_list(session, vocab_list, update)


@list_router.delete("/lists/{list_id}")
def delete_list(session: SessionDep, vocab_list: VocabListDep):
    return delete_vocabulary_list(session, vocab_list)


router.include_router(list_router)
