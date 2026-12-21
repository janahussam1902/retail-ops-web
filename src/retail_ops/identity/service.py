from datetime import timedelta
from ipaddress import IPv6Address, ip_network

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.errors import ConflictError, NotFoundError, TooManyAttemptsError, ValidationError
from ..core.security import UNKNOWN_USER_HASH, hash_password, verify_password
from .models import ROLES, User, utcnow
from .repository import UserRepository

LOGIN_WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_EMAIL = 10
MAX_FAILURES_PER_IP = 50


def _network(ip: str) -> str:
    """One IPv6 customer holds a whole /64, so it is counted as one address."""
    try:
        address = IPv6Address(ip.partition("%")[0])
    except ValueError:
        return ip
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    return str(ip_network((address, 64), strict=False))


class AuthService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = UserRepository(session)

    def login(self, email: str, password: str, ip: str) -> User | None:
        # stripped again, or spaces before the cut would give one email many counters
        email = email.strip().lower()[:320].strip()
        ip = _network(ip)
        since = utcnow() - LOGIN_WINDOW
        # saved before the password check so parallel guesses are counted too
        attempt = self.repo.add_attempt(email, ip)
        self.repo.delete_attempts_before(since)
        self.session.commit()

        by_email, by_ip = self.repo.count_attempts(email, ip, since)
        if by_email > MAX_FAILURES_PER_EMAIL or by_ip > MAX_FAILURES_PER_IP:
            self.session.delete(attempt)
            self.session.commit()
            raise TooManyAttemptsError("too many failed logins, try again in 15 minutes")

        user = self.repo.by_email(email)
        # gives the connection back while the password is hashed
        self.session.commit()
        known = user is not None and user.is_active
        valid = verify_password(password, user.password_hash if known else UNKNOWN_USER_HASH)
        if not (known and valid):
            return None
        self.repo.clear_attempts(email, ip)
        return user

    def create_user(self, email: str, password: str, role: str) -> User:
        normalised = email.strip().lower()
        if "@" not in normalised:
            raise ValidationError("a valid email address is required")
        if role not in ROLES:
            raise ValidationError(f"role must be one of {', '.join(ROLES)}")
        if self.repo.by_email(normalised):
            raise ConflictError(f"user {normalised} already exists")
        user = User(email=normalised, password_hash=hash_password(password), role=role)
        try:
            return self.repo.add(user)
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(f"user {normalised} already exists") from exc

    def set_locations(self, email: str, location_ids: list[int]) -> User:
        user = self.repo.by_email(email)
        if user is None:
            raise NotFoundError("user does not exist")
        try:
            self.repo.replace_locations(user.id, set(location_ids))
        except IntegrityError as exc:
            self.session.rollback()
            raise NotFoundError("location does not exist") from exc
        return user

    def users(self, limit: int, offset: int) -> list[tuple[User, list[int]]]:
        rows = self.repo.users(limit, offset)
        locations = self.repo.locations_of([user.id for user in rows])
        return [(user, locations[user.id]) for user in rows]

    def update_user(self, user_id: int, changes: dict, actor_id: int) -> tuple[User, list[int]]:
        user = self.repo.by_id(user_id)
        if user is None:
            raise NotFoundError(f"user {user_id} does not exist")
        # keeps at least one working admin
        if user.id == actor_id and (changes.get("role") or changes.get("is_active") is False):
            raise ConflictError("you cannot change your own role or disable yourself")
        if changes.get("role"):
            user.role = changes["role"]
        if changes.get("password"):
            self._set_password(user, changes["password"])
        if changes.get("is_active") is not None and changes["is_active"] != user.is_active:
            user.is_active = changes["is_active"]
            user.token_version += 1
        self.session.flush()
        return user, self.repo.locations_of([user.id])[user.id]

    def change_password(self, email: str, current: str, new: str, ip: str) -> bool:
        user = self.login(email, current, ip)
        if user is None:
            return False
        self._set_password(user, new)
        self.session.flush()
        return True

    @staticmethod
    def _set_password(user: User, password: str) -> None:
        user.password_hash = hash_password(password)
        # older tokens stop working
        user.token_version += 1
