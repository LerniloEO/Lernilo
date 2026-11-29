from pathlib import Path

from sqlmodel import SQLModel, Field, create_engine, Session, select

db_path = Path(__file__).parent / "resources/source/revo.db"
dictionary_source = create_engine(f"sqlite:///{db_path}")


class Nodo(SQLModel, table=True):
    __tablename__ = "nodo"
    mrk: str = Field(primary_key=True)
    art: str
    kap: str
    num: str | None = None


class Traduko(SQLModel, table=True):
    __tablename__ = "traduko"
    rowid: int | None = Field(default=None, primary_key=True, sa_column_kwargs={"autoincrement": False})
    mrk: str
    lng: str
    trd: str
    txt: str | None = None


class Varo(SQLModel, table=True):
    __tablename__ = "var"
    rowid: int | None = Field(default=None, primary_key=True, sa_column_kwargs={"autoincrement": False})
    mrk: str
    kap: str
    var: str | None = None


def get_dictionary_entries():
    with Session(dictionary_source) as session:
        words = select(Nodo.kap, Traduko.lng, Traduko.txt).join(
            Nodo, Traduko.mrk == Nodo.mrk
        )
        variant_words = select(Varo.kap, Traduko.lng, Traduko.txt).join(
            Traduko, Traduko.mrk == Varo.mrk
        )
        yield from session.exec(words.union_all(variant_words)).unique()
