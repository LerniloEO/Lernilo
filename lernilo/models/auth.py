from sqlmodel import SQLModel, Field


class ValidRefreshToken(SQLModel, table=True):
    jti: str = Field(primary_key=True)


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


class Tokens(Token):
    refresh_token: str


class TransferRefreshToken(SQLModel):
    refresh_token: str
