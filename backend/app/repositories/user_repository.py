from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole


class UserRepository:
    """ORM repository for User persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return self.db.scalar(stmt)

    def create(self, *, name: str, email: str, role: UserRole, password_hash: str) -> User:
        user = User(
            name=name.strip(),
            email=email.strip().lower(),
            role=role,
            password_hash=password_hash,
        )
        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)
        return user

    def list_ids_by_role(self, role: UserRole) -> list[int]:
        stmt = select(User.id).where(User.role == role)
        return list(self.db.scalars(stmt).all())
