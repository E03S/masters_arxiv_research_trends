from functools import lru_cache
from typing import Annotated
from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session
from app.config import Settings, get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine(url: str):
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    return create_engine(url, pool_pre_ping=True, **kwargs)


def get_session(settings: Annotated[Settings, Depends(get_settings)]):
    with Session(get_engine(settings.database_url)) as session:
        yield session


DB = Annotated[Session, Depends(get_session)]
