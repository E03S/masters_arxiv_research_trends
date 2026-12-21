from typing import Annotated
from fastapi import APIRouter, Depends
from app.config import Settings, get_settings
from app.schemas.auth import Login, Token
from app.security import issue_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(body: Login, settings: Annotated[Settings, Depends(get_settings)]):
    return Token(access_token=issue_token(body.username, body.password, settings))
