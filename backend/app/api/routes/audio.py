from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import require_teacher
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.audio import AudioUploadIn, AudioUploadOut
from app.services.cloudinary_service import CloudinaryService
from app.services.quiz_service import QuizService

router = APIRouter(prefix="/api/audio", tags=["Audio"])


@router.post("", response_model=AudioUploadOut, status_code=status.HTTP_201_CREATED)
def upload_audio(
    payload: AudioUploadIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> AudioUploadOut:
    QuizService(db).assert_teacher_owns_quiz_id(payload.quiz_id, teacher)
    uploaded = CloudinaryService(settings).upload_audio(
        filename=payload.filename,
        mime_type=payload.mime_type,
        data_base64=payload.data_base64,
        quiz_id=payload.quiz_id,
    )
    return AudioUploadOut(
        audio_url=uploaded.audio_url,
        mime_type=uploaded.mime_type,
        size_bytes=uploaded.size_bytes,
    )
