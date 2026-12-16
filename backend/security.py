"""Password hashing and minimal HS256 JWT helpers."""
import base64, hashlib, hmac, json, secrets, time
from .config import JWT_SECRET, DATA_ENCRYPTION_KEY

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def hash_password(value: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", value.encode(), salt, 310_000)
    return f"pbkdf2_sha256$310000${_b64(salt)}${_b64(digest)}"

def verify_password(value: str, encoded: str) -> bool:
    try:
        scheme, rounds_text, salt_text, expected_text = encoded.split("$", 3)
        rounds = int(rounds_text)
        if scheme != "pbkdf2_sha256" or not 100_000 <= rounds <= 1_000_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", value.encode(), _unb64(salt_text), rounds)
        return hmac.compare_digest(actual, _unb64(expected_text))
    except (ValueError, TypeError, OverflowError):
        return False

def create_token(user_id: int) -> str:
    now = int(time.time())
    header = _b64(json.dumps({"alg":"HS256","typ":"JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps({"sub":str(user_id),"iat":now,"exp":now+43200}, separators=(",", ":")).encode())
    signing = f"{header}.{payload}".encode()
    signature = _b64(hmac.new(JWT_SECRET.encode(), signing, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"

def read_token(token: str) -> int:
    try:
        header_text, payload_text, signature = token.split(".")
        header = json.loads(_unb64(header_text))
        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise ValueError("unsupported token header")
        signing = f"{header_text}.{payload_text}".encode()
        expected = _b64(hmac.new(JWT_SECRET.encode(), signing, hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("bad signature")
        claims = json.loads(_unb64(payload_text))
        now = int(time.time())
        if int(claims["exp"]) <= now or int(claims.get("iat", 0)) > now + 60:
            raise ValueError("expired or invalid token time")
        user_id = int(claims["sub"])
        if user_id <= 0:
            raise ValueError("invalid subject")
        return user_id
    except Exception:
        raise ValueError("Invalid or expired session. Please sign in again.")

def hash_admin_password(value: str) -> str:
    from argon2 import PasswordHasher
    return PasswordHasher().hash(value)

def verify_admin_password(value: str, encoded: str) -> bool:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
    try:
        return PasswordHasher().verify(encoded, value)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False

def create_admin_token(email: str, token_id: str, secret: str, lifetime_seconds: int = 1800) -> str:
    now = int(time.time())
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps({
        "iss": "itinera",
        "aud": "itinera-admin",
        "sub": email,
        "role": "admin",
        "jti": token_id,
        "iat": now,
        "exp": now + lifetime_seconds,
    }, separators=(",", ":")).encode())
    signing = f"{header}.{payload}".encode()
    signature = _b64(hmac.new(secret.encode(), signing, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"

def read_admin_token(token: str, secret: str, expected_email: str) -> dict:
    try:
        if len(token) > 4096:
            raise ValueError("Invalid admin session.")
        header_text, payload_text, signature = token.split(".")
        header = json.loads(_unb64(header_text))
        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise ValueError("Invalid admin session.")
        signing = f"{header_text}.{payload_text}".encode()
        expected = _b64(hmac.new(secret.encode(), signing, hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid admin session.")
        claims = json.loads(_unb64(payload_text))
        now = int(time.time())
        if (
            claims.get("iss") != "itinera"
            or claims.get("aud") != "itinera-admin"
            or claims.get("role") != "admin"
            or claims.get("sub") != expected_email
            or not isinstance(claims.get("jti"), str)
            or not claims["jti"]
            or int(claims["exp"]) <= now
            or int(claims.get("iat", 0)) > now + 60
        ):
            raise ValueError("Invalid admin session.")
        return claims
    except (ValueError, TypeError, KeyError, OverflowError, json.JSONDecodeError):
        raise ValueError("Invalid or expired admin session. Please sign in again.")


def encrypt_sensitive(value: str) -> str:
    """Encrypt PII before persistence. A configured Fernet key is mandatory."""
    if not DATA_ENCRYPTION_KEY:
        raise RuntimeError("DATA_ENCRYPTION_KEY is required before storing passenger/guest personal data.")
    from cryptography.fernet import Fernet
    return Fernet(DATA_ENCRYPTION_KEY.encode()).encrypt(value.encode()).decode()

def decrypt_sensitive(value: str) -> str:
    if not DATA_ENCRYPTION_KEY:
        raise RuntimeError("DATA_ENCRYPTION_KEY is required to decrypt passenger/guest personal data.")
    from cryptography.fernet import Fernet
    return Fernet(DATA_ENCRYPTION_KEY.encode()).decrypt(value.encode()).decode()


def validate_data_encryption_key() -> None:
    if not DATA_ENCRYPTION_KEY:
        raise ValueError("DATA_ENCRYPTION_KEY is required.")
    from cryptography.fernet import Fernet
    Fernet(DATA_ENCRYPTION_KEY.encode())
