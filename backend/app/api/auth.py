import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ValidationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_api_key,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.api_key import APIKey
from app.models.team import Team
from app.models.user import User

router = APIRouter(prefix="/v1/auth", tags=["Auth"])


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfile(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    team_id: uuid.UUID


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile
    api_key: str | None = None


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    """Register a new user, provision their team + API key, and return a JWT."""
    email = payload.email.strip().lower()
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("An account with this email already exists.")

    team = Team(name=f"{payload.full_name.strip()}'s Workspace")
    db.add(team)
    await db.flush()

    raw_key, key_prefix, key_hash = generate_api_key()
    db.add(APIKey(team_id=team.id, key_prefix=key_prefix, key_hash=key_hash, is_active=True))

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        team_id=team.id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(str(user.id), user.email, str(user.team_id))
    return AuthResponse(
        access_token=token,
        user=UserProfile(
            id=user.id, email=user.email, full_name=user.full_name, team_id=user.team_id
        ),
        api_key=raw_key,
    )


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    """Authenticate user credentials and return a signed JWT."""
    email = payload.email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")

    token = create_access_token(str(user.id), user.email, str(user.team_id))
    return AuthResponse(
        access_token=token,
        user=UserProfile(
            id=user.id, email=user.email, full_name=user.full_name, team_id=user.team_id
        ),
    )


@router.get("/me", response_model=UserProfile)
async def get_me(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """Return the authenticated user profile from a Bearer JWT."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("Missing Bearer JWT token.")
    claims = decode_access_token(authorization.removeprefix("Bearer ").strip())
    if claims is None:
        raise AuthenticationError("Invalid or expired JWT token.")
    user = (
        await db.execute(select(User).where(User.id == uuid.UUID(str(claims["sub"]))))
    ).scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User not found.")
    return UserProfile(id=user.id, email=user.email, full_name=user.full_name, team_id=user.team_id)


class CreateKeyRequest(BaseModel):
    expires_in_days: int = Field(default=30, ge=1, le=365)


class APIKeyItem(BaseModel):
    id: uuid.UUID
    key_prefix: str
    is_active: bool
    expires_at: datetime | None
    created_at: datetime


class CreateKeyResponse(BaseModel):
    key: APIKeyItem
    raw_key: str


async def _require_jwt_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("Missing Bearer JWT token.")
    claims = decode_access_token(authorization.removeprefix("Bearer ").strip())
    if claims is None:
        raise AuthenticationError("Invalid or expired JWT token.")
    user = (
        await db.execute(select(User).where(User.id == uuid.UUID(str(claims["sub"]))))
    ).scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User not found.")
    return user


@router.get("/keys", response_model=list[APIKeyItem])
async def list_api_keys(
    user: User = Depends(_require_jwt_user),
    db: AsyncSession = Depends(get_db),
) -> list[APIKeyItem]:
    """List all API keys for the authenticated user's team."""
    keys = (
        await db.execute(
            select(APIKey).where(APIKey.team_id == user.team_id).order_by(APIKey.created_at.desc())
        )
    ).scalars().all()
    return [
        APIKeyItem(
            id=k.id,
            key_prefix=k.key_prefix,
            is_active=k.is_active,
            expires_at=k.expires_at,
            created_at=k.created_at,
        )
        for k in keys
    ]


@router.post("/keys", response_model=CreateKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_user_api_key(
    payload: CreateKeyRequest,
    user: User = Depends(_require_jwt_user),
    db: AsyncSession = Depends(get_db),
) -> CreateKeyResponse:
    """Generate a new API key with expiry for the authenticated user's team."""
    raw_key, key_prefix, key_hash = generate_api_key()
    expires_at = datetime.now(UTC) + timedelta(days=payload.expires_in_days)
    key = APIKey(
        team_id=user.team_id,
        key_prefix=key_prefix,
        key_hash=key_hash,
        is_active=True,
        expires_at=expires_at,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return CreateKeyResponse(
        key=APIKeyItem(
            id=key.id,
            key_prefix=key.key_prefix,
            is_active=key.is_active,
            expires_at=key.expires_at,
            created_at=key.created_at,
        ),
        raw_key=raw_key,
    )


@router.delete("/keys/{key_id}", status_code=status.HTTP_200_OK)
async def revoke_user_api_key(
    key_id: uuid.UUID,
    user: User = Depends(_require_jwt_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Revoke an API key belonging to the authenticated user's team."""
    key = (
        await db.execute(
            select(APIKey).where(APIKey.id == key_id, APIKey.team_id == user.team_id)
        )
    ).scalar_one_or_none()
    if key is not None:
        key.is_active = False
        await db.commit()
    return {"status": "revoked"}
