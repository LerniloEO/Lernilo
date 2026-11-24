from fastapi import APIRouter, HTTPException
from sqlmodel import select, delete

from .deps import SessionDep, CurrentUser
from ..content.models import LikedSentence, Sentence

router = APIRouter(tags=["sentences"])


@router.get("/liked-sentences")
def list_all_ids(session: SessionDep, user: CurrentUser):
    return session.exec(
        select(Sentence.id)
        .join(LikedSentence, LikedSentence.sentence_id == Sentence.id)
        .where(LikedSentence.user_id == user.id)
        .order_by(LikedSentence.date)
    ).all()


@router.post("/liked-sentences")
def add_entry(
        session: SessionDep, user: CurrentUser,
        sentence_id: str,
):
    if session.get(Sentence, sentence_id) is None:
        raise HTTPException(status_code=404, detail="Invalid sentence entry")

    session.add(LikedSentence(
        sentence_id=sentence_id,
        user_id=user.id
    ))
    session.commit()


@router.delete("/liked-sentences")
def delete_entry(
        session: SessionDep, user: CurrentUser,
        sentence_id: str,
):
    session.exec(
        delete(LikedSentence).where(
            LikedSentence.user_id == user.id,
            LikedSentence.sentence_id == sentence_id,
        )
    )
    session.commit()
