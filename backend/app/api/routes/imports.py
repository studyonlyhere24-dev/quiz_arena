from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import require_teacher
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import BadRequestError
from app.models.user import User
from app.schemas.import_schema import (
    CsvImportIn,
    ImportReportOut,
    JsonImportIn,
    OpenTdbCommitIn,
    OpenTdbPreviewResponseOut,
)
from app.services.import_service import ImportService
from app.services.opentdb_service import OpenTdbService

router = APIRouter(tags=["Imports"])


async def _read_upload_utf8(upload: UploadFile, max_bytes: int, label: str) -> str:
    """Read an uploaded file strictly in memory with bounded size and UTF-8 validation."""
    raw = await upload.read(max_bytes + 1)
    if not raw:
        raise BadRequestError(f"Fichier {label} vide.")
    if len(raw) > max_bytes:
        raise BadRequestError(f"Fichier {label} trop volumineux ({max_bytes} octets max).")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BadRequestError(f"Le fichier {label} doit être encodé en UTF-8.") from exc


@router.post("/api/quizzes/{quiz_id}/import/csv", response_model=ImportReportOut)
def import_csv(
    quiz_id: int,
    payload: CsvImportIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> ImportReportOut:
    return ImportService(db, settings).import_csv(quiz_id, payload.content, teacher)


@router.post("/api/quizzes/{quiz_id}/import/csv/file", response_model=ImportReportOut)
async def import_csv_file(
    quiz_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> ImportReportOut:
    filename = (file.filename or "").lower()
    if filename and not filename.endswith(".csv"):
        raise BadRequestError("Extension invalide : seul un fichier .csv est accepté.")
    content = await _read_upload_utf8(file, settings.max_import_bytes, "CSV")
    return ImportService(db, settings).import_csv(quiz_id, content, teacher)


@router.post("/api/quizzes/{quiz_id}/import/sample", response_model=ImportReportOut)
def import_sample_csv(
    quiz_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> ImportReportOut:
    return ImportService(db, settings).import_sample_csv(quiz_id, teacher)


@router.post("/api/quizzes/{quiz_id}/import/json", response_model=ImportReportOut)
def import_json(
    quiz_id: int,
    payload: JsonImportIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> ImportReportOut:
    return ImportService(db, settings).import_json(quiz_id, payload, teacher)


@router.post("/api/quizzes/{quiz_id}/import/json/file", response_model=ImportReportOut)
async def import_json_file(
    quiz_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> ImportReportOut:
    filename = (file.filename or "").lower()
    if filename and not filename.endswith(".json"):
        raise BadRequestError("Extension invalide : seul un fichier .json est accepté.")
    content = await _read_upload_utf8(file, settings.max_import_bytes, "JSON")
    return ImportService(db, settings).import_json(
        quiz_id,
        JsonImportIn(content=content),
        teacher,
    )


@router.get("/api/import/opentdb/preview", response_model=OpenTdbPreviewResponseOut)
def preview_opentdb(
    category: int = Query(default=18, ge=9, le=32),
    difficulty: Literal["easy", "medium", "hard"] = Query(default="medium"),
    amount: int = Query(default=5, ge=1, le=12),
    settings: Settings = Depends(get_settings),
    _teacher: User = Depends(require_teacher),
) -> OpenTdbPreviewResponseOut:
    return OpenTdbService(settings).fetch_preview(
        category=category,
        difficulty=difficulty,
        amount=amount,
    )


@router.post("/api/quizzes/{quiz_id}/import/opentdb", response_model=ImportReportOut)
def commit_opentdb(
    quiz_id: int,
    payload: OpenTdbCommitIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> ImportReportOut:
    return ImportService(db, settings).commit_opentdb(quiz_id, payload.items, teacher)
