import base64
from collections import deque
from dataclasses import dataclass
import hashlib
import hmac
import json
import secrets
import threading
import time
from typing import Any
from uuid import UUID, uuid4

from app.core.config import Settings

try:
    from pwdlib import PasswordHash

    _PWDLIB_HASHER = PasswordHash.recommended()
    HAS_PWDLIB = True
except ImportError:  # pragma: no cover - exercised when pwdlib is not installed in venv
    _PWDLIB_HASHER = None
    HAS_PWDLIB = False

try:
    import jwt as _pyjwt

    HAS_PYJWT = True
except ImportError:  # pragma: no cover - exercised when PyJWT is not installed in venv
    _pyjwt = None
    HAS_PYJWT = False


_SCRYPT_PREFIX = "$scrypt$"
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32

_DEFAULT_INSECURE_SECRET = "dev-only-insecure-secret-change-me-32-bytes"


class TokenValidationError(Exception):
    """Raised when an access token is invalid, malformed, or expired."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _ensure_production_secret(settings: Settings) -> None:
    if settings.app_env == "production":
        if (
            not settings.jwt_secret_key
            or settings.jwt_secret_key == _DEFAULT_INSECURE_SECRET
            or len(settings.jwt_secret_key) < 32
        ):
            raise RuntimeError(
                "JWT_SECRET_KEY must be set to a strong >=32-char secret in production."
            )


def hash_password(password: str, *, allow_fallback: bool = True) -> str:
    """Hash a plaintext password using Argon2id (pwdlib), or scrypt fallback in dev/test."""
    if HAS_PWDLIB and _PWDLIB_HASHER is not None:
        return _PWDLIB_HASHER.hash(password)
    if not allow_fallback:
        raise RuntimeError("pwdlib[argon2] is required for password hashing in production.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    dk_b64 = base64.urlsafe_b64encode(derived).decode("ascii")
    return f"{_SCRYPT_PREFIX}{_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${dk_b64}"


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id or scrypt hash."""
    if not password or not password_hash:
        return False
    if password_hash.startswith(_SCRYPT_PREFIX):
        try:
            parts = password_hash[len(_SCRYPT_PREFIX) :].split("$")
            if len(parts) != 5:
                return False
            n, r, p = int(parts[0]), int(parts[1]), int(parts[2])
            salt = base64.urlsafe_b64decode(parts[3].encode("ascii"))
            expected = base64.urlsafe_b64decode(parts[4].encode("ascii"))
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=n,
                r=r,
                p=p,
                dklen=len(expected),
            )
            return hmac.compare_digest(actual, expected)
        except Exception:
            return False
    if HAS_PWDLIB and _PWDLIB_HASHER is not None:
        try:
            return _PWDLIB_HASHER.verify(password, password_hash)
        except Exception:
            return False
    return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_access_token(
    *,
    user_id: UUID,
    workspace_id: UUID,
    platform_role: str,
    workspace_role: str,
    settings: Settings,
    expires_minutes: int | None = None,
) -> str:
    """Create a short-lived signed HS256 JWT access token."""
    _ensure_production_secret(settings)
    now = int(time.time())
    ttl_seconds = (expires_minutes or settings.access_token_expire_minutes) * 60
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "wid": str(workspace_id),
        "prole": platform_role,
        "wrole": workspace_role,
        "type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + ttl_seconds,
        "jti": str(uuid4()),
    }
    if HAS_PYJWT and _pyjwt is not None:
        return _pyjwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")

    header_b64 = _b64url_encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify and decode an HS256 JWT access token."""
    _ensure_production_secret(settings)
    if not token or token.count(".") != 2:
        raise TokenValidationError("INVALID_TOKEN", "Access token is malformed.")

    if HAS_PYJWT and _pyjwt is not None:
        try:
            claims = _pyjwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=["HS256"],
                issuer=settings.jwt_issuer,
                audience=settings.jwt_audience,
                options={"require": ["sub", "wid", "type", "iss", "aud", "exp"]},
            )
        except _pyjwt.ExpiredSignatureError as exc:
            raise TokenValidationError("TOKEN_EXPIRED", "Access token has expired.") from exc
        except _pyjwt.InvalidTokenError as exc:
            raise TokenValidationError("INVALID_TOKEN", "Access token is invalid.") from exc
    else:
        try:
            header_b64, payload_b64, sig_b64 = token.split(".")
            header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
            if header.get("alg") != "HS256" or header.get("typ") != "JWT":
                raise TokenValidationError("INVALID_TOKEN", "Unsupported token header.")
            signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
            expected_sig = hmac.new(
                settings.jwt_secret_key.encode("utf-8"),
                signing_input,
                hashlib.sha256,
            ).digest()
            actual_sig = _b64url_decode(sig_b64)
            if not hmac.compare_digest(actual_sig, expected_sig):
                raise TokenValidationError("INVALID_TOKEN", "Invalid token signature.")
            claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        except TokenValidationError:
            raise
        except Exception as exc:
            raise TokenValidationError("INVALID_TOKEN", "Access token is malformed.") from exc

        now = int(time.time())
        exp = claims.get("exp")
        if not isinstance(exp, (int, float)) or exp <= now:
            raise TokenValidationError("TOKEN_EXPIRED", "Access token has expired.")
        if claims.get("iss") != settings.jwt_issuer or claims.get("aud") != settings.jwt_audience:
            raise TokenValidationError("INVALID_TOKEN", "Invalid token issuer or audience.")

    if claims.get("type") != "access":
        raise TokenValidationError("INVALID_TOKEN", "Invalid token type.")
    if not claims.get("sub") or not claims.get("wid"):
        raise TokenValidationError("INVALID_TOKEN", "Access token missing required claims.")
    return claims


def generate_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hex digest of an opaque refresh token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a cryptographically random CSRF double-submit token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Constant-time verification of double-submit CSRF cookie and header."""
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


@dataclass
class _RateBucket:
    timestamps: deque[float]


class InMemoryRateLimiter:
    """Lightweight sliding-window in-memory rate limiter (no Redis required)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, _RateBucket] = {}

    def check_and_record(
        self,
        key: str,
        *,
        max_attempts: int,
        window_seconds: int,
    ) -> bool:
        """Return True if allowed (and record attempt), False if rate limit exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _RateBucket(timestamps=deque())
                self._buckets[key] = bucket
            while bucket.timestamps and bucket.timestamps[0] < cutoff:
                bucket.timestamps.popleft()
            if len(bucket.timestamps) >= max_attempts:
                return False
            bucket.timestamps.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


auth_rate_limiter = InMemoryRateLimiter()
