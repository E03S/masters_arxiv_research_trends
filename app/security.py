from datetime import datetime, timedelta, timezone
from typing import Annotated
from secrets import compare_digest
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.config import Settings, get_settings

bearer = HTTPBearer(auto_error=False)


def unauthorized():
    return HTTPException(401, "Invalid or missing credentials", headers={"WWW-Authenticate": "Bearer"})


def issue_token(username: str, password: str, settings: Settings):
    valid_user = compare_digest(username.encode(), settings.username.encode())
    valid_password = compare_digest(password.encode(), settings.password.encode())
    if not (valid_user and valid_password):
        raise unauthorized()
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": settings.username, "iat": now,
                       "exp": now + timedelta(minutes=settings.token_minutes)},
                      settings.jwt_secret, algorithm="HS256")


def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
                 settings: Annotated[Settings, Depends(get_settings)]) -> str:
    if credentials is None:
        raise unauthorized()
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=["HS256"],
                             options={"require": ["sub", "exp"]})
        if payload["sub"] != settings.username:
            raise unauthorized()
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    return payload["sub"]


User = Annotated[str, Depends(current_user)]
