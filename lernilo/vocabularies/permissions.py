from fastapi import HTTPException

from ..models import User, Vocabulary, VocabularyList


def check_vocabulary_list_owner(vocabulary_list: VocabularyList, user: User):
    """Checks if the `user` is the owner of `vocabulary_list`"""
    return vocabulary_list.owner == user


def validate_vocabulary_list_owner(vocabulary_list: VocabularyList, user: User):
    """
    Raises an error if the `user` is not the owner of the vocabulary list

    Raises:
        HTTPException: if the user is not the owner of this vocabulary list
    """
    if not check_vocabulary_list_owner(vocabulary_list, user):
        raise HTTPException(403, "You do not have permission to access this vocab list")


def check_vocabulary_owner(vocabulary: Vocabulary, user: User):
    """Checks if the `user` is the owner of all lists containing `vocabulary`"""
    return all(l.owner == user for l in vocabulary.lists)


def validate_vocabulary_owner(vocabulary: Vocabulary, user: User):
    """
    Raises an error if `user` is not the owner of all lists containing `vocabulary`

    Raises:
        HTTPException: if the user is not the owner of this vocabulary
    """
    if not check_vocabulary_owner(vocabulary, user):
        raise HTTPException(403, "You do not have permission to access this vocab")
