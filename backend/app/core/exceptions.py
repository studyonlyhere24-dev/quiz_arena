class AppError(Exception):
    """Base domain exception translated into an HTTP response by FastAPI handlers."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class BadRequestError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=400, detail=detail)


class UnauthorizedError(AppError):
    def __init__(self, detail: str = "Authentification requise.") -> None:
        super().__init__(status_code=401, detail=detail)


class ForbiddenError(AppError):
    def __init__(self, detail: str = "Droits insuffisants pour cette action.") -> None:
        super().__init__(status_code=403, detail=detail)


class NotFoundError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=404, detail=detail)


class ConflictError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=409, detail=detail)


class ServiceUnavailableError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=503, detail=detail)
