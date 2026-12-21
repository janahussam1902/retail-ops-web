from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .models import LoginAttempt, User, UserLocation


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email.strip().lower()))

    def add(self, user: User) -> User:
        self.session.add(user)
        self.session.flush()
        return user

    def by_id(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def users(self, limit: int, offset: int) -> list[User]:
        return list(
            self.session.scalars(select(User).order_by(User.email).limit(limit).offset(offset))
        )

    def locations_of(self, user_ids: list[int]) -> dict[int, list[int]]:
        found: dict[int, list[int]] = {user_id: [] for user_id in user_ids}
        rows = self.session.execute(
            select(UserLocation.user_id, UserLocation.location_id)
            .where(UserLocation.user_id.in_(user_ids))
            .order_by(UserLocation.location_id)
        )
        for user_id, location_id in rows:
            found[user_id].append(location_id)
        return found

    def replace_locations(self, user_id: int, location_ids: set[int]) -> None:
        self.session.execute(delete(UserLocation).where(UserLocation.user_id == user_id))
        self.session.add_all(
            UserLocation(user_id=user_id, location_id=location_id) for location_id in location_ids
        )
        self.session.flush()

    def add_attempt(self, email: str, ip: str) -> LoginAttempt:
        attempt = LoginAttempt(email=email, ip=ip)
        self.session.add(attempt)
        self.session.flush()
        return attempt

    def delete_attempts_before(self, moment: datetime) -> None:
        old = (
            select(LoginAttempt.id)
            .where(LoginAttempt.created_at < moment)
            .with_for_update(skip_locked=True)
        )
        self.session.execute(
            delete(LoginAttempt)
            .where(LoginAttempt.id.in_(old))
            .execution_options(synchronize_session=False)
        )

    def count_attempts(self, email: str, ip: str, since: datetime) -> tuple[int, int]:
        row = self.session.execute(
            select(func.count().filter(LoginAttempt.email == email), func.count()).where(
                LoginAttempt.ip == ip, LoginAttempt.created_at >= since
            )
        ).one()
        return row[0], row[1]

    def clear_attempts(self, email: str, ip: str) -> None:
        self.session.execute(
            delete(LoginAttempt).where(LoginAttempt.email == email, LoginAttempt.ip == ip)
        )
