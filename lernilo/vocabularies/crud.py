import uuid

from sqlmodel import Session, select

from ..db_utils import select_and_count_items, update, delete
from ..models import User, Vocabulary, VocabularyList, VocabularyListCreate, VocabularyListUpdate, VocabularyCreate, \
    VocabularyUpdate, VocabulariesPublic, VocabularyListsPublic


def get_vocab_by_id(session: Session, vocab_id: uuid.UUID):
    vocab = session.exec(select(Vocabulary).where(Vocabulary.id == vocab_id)).first()
    return vocab


def get_vocabulary_list_by_id(session: Session, list_id: uuid.UUID):
    vocab_list = session.exec(select(VocabularyList).where(VocabularyList.id == list_id)).first()
    return vocab_list


def list_all_vocabularies(session: Session, offset: int = 0, limit: int = 100, list_id: uuid.UUID | None = None):
    condition = None
    if list_id:
        vocab_list = get_vocabulary_list_by_id(session, list_id)

        if vocab_list:
            condition = Vocabulary.lists.any(VocabularyList.id == list_id)

    items, count = select_and_count_items(session, Vocabulary, offset, limit, condition)
    return VocabulariesPublic(vocabularies=items, count=count)  # type: ignore


def list_all_vocabulary_lists(session: Session, offset: int = 0, limit: int = 100, user: User | None = None):
    items, count = select_and_count_items(
        session, VocabularyList, offset, limit,
        (VocabularyList.owner == user) if user is not None else None
    )
    return VocabularyListsPublic(lists=items, count=count)  # type: ignore


def create_vocabulary(session: Session, vocab_create: VocabularyCreate):
    from .dependencies import get_existing_vocab_list
    vocab = Vocabulary.model_validate(vocab_create)
    vocab.lists.append(get_existing_vocab_list(session, vocab_create.list_id))

    session.add(vocab)
    session.commit()
    session.refresh(vocab)

    return vocab


def create_vocabulary_list(session: Session, vocab_list_create: VocabularyListCreate, owner_id: str):
    # Need to specify owner_id manually, owner itself won't work
    vocab_list = VocabularyList.model_validate(vocab_list_create, update={"owner_id": owner_id})
    session.add(vocab_list)
    session.commit()
    session.refresh(vocab_list)
    return vocab_list


def update_vocabulary(session: Session, item: Vocabulary, update_item: VocabularyUpdate):
    from .dependencies import get_existing_vocab_list
    update_dict = update_item.model_dump(exclude_unset=True)
    item = update(session, item, update_dict)
    if update_item.list_id is not None:
        vocab_list = get_existing_vocab_list(session, update_item.list_id)
        item.lists = [vocab_list]

        session.add(item)
        session.commit()
        session.refresh(item)

    return item


def update_vocabulary_list(session: Session, item: VocabularyList, update_item: VocabularyListUpdate):
    return update(session, item, update_item.model_dump(exclude_unset=True))


def delete_vocabulary(session: Session, item: Vocabulary):
    return delete(session, item)


def delete_vocabulary_list(session: Session, item: VocabularyList):
    return delete(session, item)
