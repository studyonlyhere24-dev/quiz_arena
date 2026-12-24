from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Authenticate the caller via a signed Bearer JWT and load their user record."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError("Authentification requise.")

    token_payload = decode_access_token(credentials.credentials, settings=settings)
    if token_payload is None:
        raise UnauthorizedError("Session expirée ou invalide.")

    user = UserRepository(db).get_by_id(token_payload.user_id)
    if user is None:
        raise UnauthorizedError("Compte introuvable.")
    return user


def require_role(required_role: UserRole) -> Callable[[User], User]:
    """Build a dependency verifying the authenticated user holds the required role."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role != required_role:
            raise ForbiddenError("Droits insuffisants pour cette action.")
        return current_user

    return _checker


require_teacher = require_role(UserRole.TEACHER)
require_student = require_role(UserRole.STUDENT)
