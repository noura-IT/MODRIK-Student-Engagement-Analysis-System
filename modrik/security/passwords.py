"""Password hashing (bcrypt) and password rules. Plaintext passwords are never stored or logged."""
import secrets
import string
import bcrypt
from ..services.errors import ValidationFailed

BCRYPT_ROUNDS = 12          # tests lower this for speed; never below 10 in a real deployment
MIN_LENGTH = 12
MAX_BYTES = 72              # bcrypt ignores everything beyond 72 bytes, so longer passwords are refused

BLOCKED_SUBSTRINGS = ("password", "passw0rd", "qwerty", "123456", "letmein", "welcome", "iloveyou", "admin",
                      "modrik", "changeme", "abc123", "111111", "000000")
COMMON = frozenset("""
passwordpassword password1234 password12345 1234567890123 12345678901234 qwertyuiop123 qwertyuiopasdf
letmein123456 welcome123456 iloveyou12345 administrator1 administrator123 changemenow123 universityuniversity
studentstudent teacherteacher""".split())
_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_dummy_hash = None


def validate_password(password: str, username: str = None):
    if not isinstance(password, str):
        raise ValidationFailed("password must be text")
    if len(password) < MIN_LENGTH:
        raise ValidationFailed(f"password must be at least {MIN_LENGTH} characters")
    if len(password.encode("utf-8")) > MAX_BYTES:
        raise ValidationFailed(f"password must be at most {MAX_BYTES} bytes")
    low = password.lower()
    if low in COMMON or any(s in low for s in BLOCKED_SUBSTRINGS):
        raise ValidationFailed("password is too common or predictable")
    if len(set(low)) < 5:
        raise ValidationFailed("password is too repetitive")
    if username and username.lower() in low:
        raise ValidationFailed("password must not contain the username")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, password_hash) -> bool:
    if not password_hash or not isinstance(password, str) or len(password.encode("utf-8")) > MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def burn_time():
    """Spend about the same time as a real check, so unknown users cannot be told apart by response time."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("dummy-password-for-timing")
    verify_password("another-dummy-password", _dummy_hash)


def generate_temporary_password(username: str = None) -> str:
    while True:
        pw = "".join(secrets.choice(_ALPHABET) for _ in range(16))
        try:
            validate_password(pw, username)
            return pw
        except ValidationFailed:
            continue

