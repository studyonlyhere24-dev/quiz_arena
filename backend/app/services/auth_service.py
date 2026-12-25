from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
)
from app.core.security import (
    create_access_token,
    hash_password,
    safe_timing_equal,
    verify_password,
)
from app.models.user import UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserOut


class AuthService:
    """Authentication and registration business logic (Argon2id + JWT)."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.users = UserRepository(db)

    def login(self, payload: LoginRequest) -> AuthResponse:
        email = payload.email.strip().lower()
        if not email or not payload.password:
            raise BadRequestError("Email et mot de passe requis.")

        user = self.users.get_by_email(email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Identifiants invalides.")

        token = create_access_token(user.id, user.role.value, settings=self.settings)
        return AuthResponse(access_token=token, user=UserOut.model_validate(user))

    def register(self, payload: RegisterRequest) -> AuthResponse:
        name = payload.name.strip()
        email = payload.email.strip().lower()
        institution_code = payload.institution_code.strip()

        if len(name) < 2:
            raise BadRequestError("Veuillez renseigner un nom valide.")
        if len(payload.password) < 8:
            raise BadRequestError("Le mot de passe doit contenir au moins 8 caractères.")

        if payload.role == UserRole.TEACHER:
            configured_code = self.settings.teacher_invite_code.strip()
            if not configured_code:
                if self.settings.environment in ("production", "staging"):
                    raise ForbiddenError(
                        "Inscription enseignant désactivée sans code établissement configuré."
                    )
                if len(institution_code) < 3:
                    raise BadRequestError(
                        "Veuillez saisir un code établissement (3 caractères minimum)."
                    )
            elif not safe_timing_equal(institution_code, configured_code):
                raise ForbiddenError("Code établissement incorrect.")

        if self.users.get_by_email(email) is not None:
            raise ConflictError("Un compte existe déjà avec cette adresse email.")

        try:
            user = self.users.create(
                name=name,
                email=email,
                role=payload.role,
                password_hash=hash_password(payload.password),
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Un compte existe déjà avec cette adresse email.") from exc
        token = create_access_token(user.id, user.role.value, settings=self.settings)
        return AuthResponse(access_token=token, user=UserOut.model_validate(user))
