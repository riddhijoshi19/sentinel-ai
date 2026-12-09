from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from sentinel_ai.core.config import Settings, get_settings
from sentinel_ai.core.security import (
    AuthenticatedUser,
    Role,
    create_access_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role


# Single local demo account; production uses the configured operator instead.
_DEV_USERS: dict[str, tuple[str, Role, str]] = {
    "admin": ("user-adm-1", "admin", hash_password("admin-pass")),
}


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    record: tuple[str, Role, str] | None = None
    if settings.environment == "production":
        if (
            payload.username == settings.operator_username
            and settings.operator_password_hash
        ):
            record = (
                "operator",
                "admin",
                settings.operator_password_hash.get_secret_value(),
            )
    else:
        record = _DEV_USERS.get(payload.username)
    if record is None or not verify_password(payload.password, record[2]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    user = AuthenticatedUser(
        user_id=record[0], username=payload.username, role=record[1]
    )
    token = create_access_token(user, settings)
    return TokenResponse(access_token=token, role=user.role)
