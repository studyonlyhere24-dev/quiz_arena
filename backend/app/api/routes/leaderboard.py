from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.leaderboard import LeaderboardResponseOut
from app.services.leaderboard_service import LeaderboardService

router = APIRouter(tags=["Leaderboard"])


@router.get("/api/quizzes/{quiz_id}/leaderboard", response_model=LeaderboardResponseOut)
def get_leaderboard(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LeaderboardResponseOut:
    return LeaderboardService(db).get_leaderboard(quiz_id, current_user)
