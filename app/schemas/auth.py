from pydantic import BaseModel, Field
from typing import Literal


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1000)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
