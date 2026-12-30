"""Pure scoring, ranking, quota selection, and server-clock helper functions.

Zero framework or database imports so every rule can be unit-tested directly.
"""

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, TypeVar

DifficultyLiteral = Literal["EASY", "MEDIUM", "HARD"]
T = TypeVar("T")


def round2(value: float) -> float:
    """Round using standard half-up rounding to 2 decimals matching JS round2."""
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class ScoringRule:
    points_correct: float
    points_wrong: float
    points_empty: float


@dataclass(frozen=True)
class ScoredAnswerInput:
    selected_index: int | None
    correct_index: int
    difficulty: DifficultyLiteral


@dataclass(frozen=True)
class ScoreBreakdown:
    score: float
    correct_count: int
    wrong_count: int
    empty_count: int
    per_item_points: list[float]


@dataclass(frozen=True)
class RankableAttempt:
    student_id: int
    student_name: str
    score: float
    correct_count: int
    wrong_count: int
    empty_count: int
    elapsed_seconds: int
    submitted_at: datetime
    difficulty_results: list[tuple[DifficultyLiteral, bool]] = field(default_factory=list)
    language_used: str = "fr"


@dataclass(frozen=True)
class RankedEntry:
    rank: int
    student_id: int
    student_name: str
    score: float
    correct_count: int
    wrong_count: int
    empty_count: int
    elapsed_seconds: int
    submitted_at: datetime
    language_used: str = "fr"


@dataclass(frozen=True)
class LeaderboardStats:
    average: float
    median: float
    max_score: float
    min_score: float
    success_by_difficulty: dict[DifficultyLiteral, float]


def calculate_weighted_score(
    items: Sequence[ScoredAnswerInput],
    rule: ScoringRule,
) -> ScoreBreakdown:
    """Compute weighted quiz score and per-item earned points."""
    correct_count = 0
    wrong_count = 0
    empty_count = 0
    per_item_points: list[float] = []

    for item in items:
        if item.selected_index is None:
            empty_count += 1
            per_item_points.append(rule.points_empty)
        elif item.selected_index == item.correct_index:
            correct_count += 1
            per_item_points.append(rule.points_correct)
        else:
            wrong_count += 1
            per_item_points.append(rule.points_wrong)

    raw_score = (
        correct_count * rule.points_correct
        + wrong_count * rule.points_wrong
        + empty_count * rule.points_empty
    )
    return ScoreBreakdown(
        score=round2(raw_score),
        correct_count=correct_count,
        wrong_count=wrong_count,
        empty_count=empty_count,
        per_item_points=per_item_points,
    )


def rank_entries(entries: Sequence[RankableAttempt]) -> list[RankedEntry]:
    """Rank finished attempts by score DESC, elapsed_seconds ASC, submitted_at ASC."""
    ordered = sorted(
        entries,
        key=lambda e: (-e.score, e.elapsed_seconds, ensure_utc(e.submitted_at)),
    )
    return [
        RankedEntry(
            rank=index + 1,
            student_id=entry.student_id,
            student_name=entry.student_name,
            score=entry.score,
            correct_count=entry.correct_count,
            wrong_count=entry.wrong_count,
            empty_count=entry.empty_count,
            elapsed_seconds=entry.elapsed_seconds,
            submitted_at=ensure_utc(entry.submitted_at),
            language_used=entry.language_used,
        )
        for index, entry in enumerate(ordered)
    ]


def compute_leaderboard_stats(entries: Sequence[RankableAttempt]) -> LeaderboardStats:
    """Compute aggregate score metrics and per-difficulty accuracy percentages."""
    if not entries:
        return LeaderboardStats(
            average=0.0,
            median=0.0,
            max_score=0.0,
            min_score=0.0,
            success_by_difficulty={"EASY": 0.0, "MEDIUM": 0.0, "HARD": 0.0},
        )

    scores = sorted(e.score for e in entries)
    total = sum(scores)
    mid = len(scores) // 2
    if len(scores) % 2 == 1:
        median = scores[mid]
    else:
        median = (scores[mid - 1] + scores[mid]) / 2.0

    buckets: dict[DifficultyLiteral, list[int]] = {
        "EASY": [0, 0],
        "MEDIUM": [0, 0],
        "HARD": [0, 0],
    }
    for entry in entries:
        for difficulty, is_correct in entry.difficulty_results:
            buckets[difficulty][1] += 1
            if is_correct:
                buckets[difficulty][0] += 1

    def pct(diff: DifficultyLiteral) -> float:
        ok, count = buckets[diff]
        if count == 0:
            return 0.0
        return round2((ok / count) * 100.0)

    return LeaderboardStats(
        average=round2(total / len(scores)),
        median=round2(median),
        max_score=round2(scores[-1]),
        min_score=round2(scores[0]),
        success_by_difficulty={
            "EASY": pct("EASY"),
            "MEDIUM": pct("MEDIUM"),
            "HARD": pct("HARD"),
        },
    )


def select_questions_by_quota(
    pool: Sequence[T],
    get_difficulty: Callable[[T], DifficultyLiteral],
    quotas: dict[DifficultyLiteral, int],
    rng: random.Random | None = None,
) -> list[T]:
    """Randomly draw up to quota count per difficulty in EASY, MEDIUM, HARD order."""
    generator = rng or random.SystemRandom()
    selected: list[T] = []
    for diff in ("EASY", "MEDIUM", "HARD"):
        needed = max(0, quotas.get(diff, 0))
        if needed == 0:
            continue
        candidates = [item for item in pool if get_difficulty(item) == diff]
        shuffled = list(candidates)
        generator.shuffle(shuffled)
        selected.extend(shuffled[:needed])
    return selected


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def is_attempt_expired(
    deadline_at: datetime,
    network_margin_seconds: int,
    now: datetime | None = None,
) -> bool:
    """Return True when server time strictly exceeds deadline + bounded network margin."""
    current = ensure_utc(now or datetime.now(UTC))
    cutoff = ensure_utc(deadline_at) + timedelta(seconds=max(0, network_margin_seconds))
    return current > cutoff


def compute_elapsed_seconds(
    started_at: datetime,
    duration_seconds: int,
    network_margin_seconds: int,
    now: datetime | None = None,
) -> int:
    """Clamp elapsed duration between 1 second and duration + network margin."""
    current = ensure_utc(now or datetime.now(UTC))
    started = ensure_utc(started_at)
    raw = round((current - started).total_seconds())
    upper_bound = max(1, duration_seconds + max(0, network_margin_seconds))
    return min(max(1, raw), upper_bound)


def can_transition_attempt(current_status: str, target_status: str) -> bool:
    """Enforce strict one-way attempt state machine transitions."""
    allowed = {
        "IN_PROGRESS": {"SUBMITTED", "EXPIRED"},
        "SUBMITTED": set(),
        "EXPIRED": set(),
    }
    return target_status in allowed.get(current_status, set())
