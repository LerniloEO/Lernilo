from typing import Any

from sqlmodel import Session, select, func, SQLModel

# TODO: This file is only used by vocabs. Why don't move it there?

def select_and_count_items(session: Session, cls, offset: int = 0, limit: int = 100, condition=None):
    count_statement = select(func.count()).select_from(cls)
    base_query = select(cls)

    if condition is not None:
        count_statement = count_statement.where(condition)
        base_query = base_query.where(condition)

    count = session.exec(count_statement).one()
    items = session.exec(base_query.offset(offset).limit(limit)).all()
    return items, count


def update(
        session: Session,
        item: SQLModel,
        update_item: dict[str, Any] | SQLModel,
        extra_update: dict[str, Any] = None
):
    if extra_update is None:
        extra_update = {}
    item.sqlmodel_update(update_item, update=extra_update)
    session.add(item)
    session.commit()
    session.refresh(item)

    return item


def delete(session: Session, item: SQLModel):
    session.delete(item)
    session.commit()
