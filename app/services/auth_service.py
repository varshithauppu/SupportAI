import base64
import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.database.models import StaffUser


PASSWORD_HASH_N = 2**15
PASSWORD_HASH_R = 8
PASSWORD_HASH_P = 1
PASSWORD_HASH_LENGTH = 64
PASSWORD_SALT_LENGTH = 16
MIN_PASSWORD_LENGTH = 12
ACCESS_TOKEN_SECONDS = 60 * 60
PLACEHOLDER_VALUES = {
    "",
    "admin",
    "change-me",
    "change-me-before-production",
    "changeme",
    "password",
    "replace-me",
    "replace-with-a-unique-password-of-at-least-12-characters",
    "replace-with-at-least-32-random-characters",
    "secret",
}


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def is_placeholder(value: str | None) -> bool:
    if value is None:
        return True
    normalized = value.strip().lower()
    return normalized in PLACEHOLDER_VALUES or normalized.startswith("replace-with-")


def is_strong_token_secret(value: str | None) -> bool:
    return bool(
        value
        and not is_placeholder(value)
        and len(value.encode("utf-8")) >= 32
        and len(set(value)) >= 12
    )


def validate_production_auth_config(config: Settings) -> None:
    if config.app_env.strip().lower() != "production":
        return

    if is_placeholder(config.admin_username):
        raise RuntimeError("ADMIN_USERNAME must be configured with a non-placeholder value in production")
    if is_placeholder(config.admin_password) or len(config.admin_password or "") < MIN_PASSWORD_LENGTH:
        raise RuntimeError("ADMIN_PASSWORD must be a non-placeholder password of at least 12 characters in production")
    if not is_strong_token_secret(config.auth_token_secret):
        raise RuntimeError("AUTH_TOKEN_SECRET must be a non-placeholder, random secret of at least 32 characters in production")


def hash_password(password: str) -> str:
    if not MIN_PASSWORD_LENGTH <= len(password) <= 256:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} and at most 256 characters")
    salt = secrets.token_bytes(PASSWORD_SALT_LENGTH)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=PASSWORD_HASH_N,
        r=PASSWORD_HASH_R,
        p=PASSWORD_HASH_P,
        dklen=PASSWORD_HASH_LENGTH,
        maxmem=128 * 1024 * 1024,
    )
    return "$".join(
        (
            "scrypt",
            str(PASSWORD_HASH_N),
            str(PASSWORD_HASH_R),
            str(PASSWORD_HASH_P),
            _b64encode(salt),
            _b64encode(derived),
        )
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, n, r, p, salt_text, expected_text = stored_hash.split("$", 5)
        if algorithm != "scrypt":
            return False
        n_value, r_value, p_value = int(n), int(r), int(p)
        if (n_value, r_value, p_value) != (PASSWORD_HASH_N, PASSWORD_HASH_R, PASSWORD_HASH_P):
            return False
        salt = _b64decode(salt_text)
        expected = _b64decode(expected_text)
        if len(salt) != PASSWORD_SALT_LENGTH or len(expected) != PASSWORD_HASH_LENGTH:
            return False
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n_value,
            r=r_value,
            p=p_value,
            dklen=len(expected),
            maxmem=128 * 1024 * 1024,
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def create_access_token(
    user_id: str,
    secret: str,
    now: int | None = None,
) -> str:
    if not is_strong_token_secret(secret):
        raise ValueError("AUTH_TOKEN_SECRET must be a non-placeholder, random secret of at least 32 characters")
    issued_at = int(datetime.now(timezone.utc).timestamp()) if now is None else now
    payload = json.dumps(
        {"sub": user_id, "iat": issued_at, "exp": issued_at + ACCESS_TOKEN_SECONDS},
        separators=(",", ":"),
    ).encode("utf-8")
    encoded_payload = _b64encode(payload)
    signature = hmac.new(
        secret.encode("utf-8"),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{encoded_payload}.{_b64encode(signature)}"


def read_access_token(
    token: str,
    secret: str,
    now: int | None = None,
) -> str | None:
    if not is_strong_token_secret(secret) or len(token) > 4096:
        return None
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        expected_signature = hmac.new(
            secret.encode("utf-8"),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(_b64decode(encoded_signature), expected_signature):
            return None
        payload = json.loads(_b64decode(encoded_payload))
        if not isinstance(payload, dict):
            return None
        current_time = int(datetime.now(timezone.utc).timestamp()) if now is None else now
        if (
            not isinstance(payload.get("sub"), str)
            or not isinstance(payload.get("exp"), int)
            or payload["exp"] <= current_time
        ):
            return None
        return payload["sub"]
    except (ValueError, TypeError, AttributeError, json.JSONDecodeError):
        return None


def authenticate_staff(
    db: Session,
    username: str,
    password: str,
) -> StaffUser | None:
    user = db.scalar(select(StaffUser).where(StaffUser.username == username))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        return None
    return user


def staff_from_access_token(
    db: Session,
    token: str,
    secret: str,
) -> StaffUser | None:
    user_id = read_access_token(token, secret)
    user = db.get(StaffUser, user_id) if user_id else None
    if not user or not user.is_active:
        return None
    return user


def require_staff_role(
    staff: StaffUser,
    allowed_roles: set[str] | frozenset[str],
) -> StaffUser:
    if staff.role not in allowed_roles:
        raise PermissionError("Insufficient permissions")
    return staff


def bootstrap_admin(db: Session, config: Settings = settings) -> StaffUser | None:
    username = config.admin_username.strip() if config.admin_username else ""
    password = config.admin_password or ""
    token_secret = config.auth_token_secret or ""

    if is_placeholder(username) or is_placeholder(password):
        return None
    if len(password) < MIN_PASSWORD_LENGTH:
        raise RuntimeError("ADMIN_PASSWORD must be at least 12 characters")
    if not is_strong_token_secret(token_secret):
        raise RuntimeError("AUTH_TOKEN_SECRET must be a non-placeholder, random secret of at least 32 characters")

    existing = db.scalar(select(StaffUser).where(StaffUser.username == username))
    if existing:
        if existing.role != "administrator" or not existing.is_active:
            raise RuntimeError("Configured bootstrap account exists but is not an active administrator")
        return existing

    admin = StaffUser(
        id=uuid.uuid4().hex,
        username=username,
        password_hash=hash_password(password),
        role="administrator",
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def create_staff_user(
    db: Session,
    username: str,
    password: str,
    role: str,
) -> StaffUser:
    if role not in {"administrator", "support_agent"}:
        raise ValueError("Role must be administrator or support_agent")
    if is_placeholder(username):
        raise ValueError("Username cannot be a placeholder")
    if db.scalar(select(StaffUser).where(StaffUser.username == username)):
        raise ValueError("Username is already in use")
    user = StaffUser(
        id=uuid.uuid4().hex,
        username=username,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
