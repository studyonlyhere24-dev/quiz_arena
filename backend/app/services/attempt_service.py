from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AppError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models.attempt import Attempt, AttemptItem, AttemptStatus
from app.models.quiz import QuizKind, QuizLanguage, QuizStatus
from app.models.user import User, UserRole
from app.repositories.attempt_repository import AttemptRepository
from app.repositories.quiz_repository import QuizRepository
from app.schemas.attempt import (
    AttemptResultOut,
    AttemptSessionOut,
    AudioPlayOut,
    CorrectionItemOut,
    DraftAnswerIn,
    ExamQuestionOut,
)
from app.schemas.question import QuestionOptionOut
from app.services.bilingual import (
    LanguageLiteral,
    normalize_lang_code,
    resolve_localized_optional_text,
    resolve_localized_options,
    resolve_localized_text,
    resolve_requested_language,
)
from app.services.scoring import (
    ScoredAnswerInput,
    ScoringRule,
    calculate_weighted_score,
    can_transition_attempt,
    compute_elapsed_seconds,
    ensure_utc,
    is_attempt_expired,
    select_questions_by_quota,
)


class AttemptService:
    """Anti-cheat exam flow: quota draw, row locking, server clock, and sealed grading."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.quizzes = QuizRepository(db)
        self.attempts = AttemptRepository(db)

    def _assert_read_access(self, attempt: Attempt, user: User) -> None:
        if user.role == UserRole.STUDENT and attempt.student_id != user.id:
            raise ForbiddenError("Accès interdit à cette tentative.")
        if user.role == UserRole.TEACHER and attempt.quiz.created_by != user.id:
            raise ForbiddenError("Accès interdit à cette tentative.")

    def _assert_student_owner(self, attempt: Attempt, student: User) -> None:
        if attempt.student_id != student.id:
            raise ForbiddenError("Accès interdit à cette tentative.")

    def _ordered_items(self, attempt: Attempt) -> list[AttemptItem]:
        return sorted(attempt.items, key=lambda item: item.position)

    def _to_session_out(
        self, attempt: Attempt, *, requested_lang: LanguageLiteral | None = None
    ) -> AttemptSessionOut:
        quiz = attempt.quiz
        default_lang = normalize_lang_code(quiz.exam_language)
        allow = bool(quiz.allow_student_language_choice)
        stored_lang = normalize_lang_code(
            getattr(attempt, "language_used", default_lang), default=default_lang
        )
        active_lang = resolve_requested_language(
            default_lang, allow, requested_lang if requested_lang is not None else stored_lang
        )

        display_title = resolve_localized_text(
            target_lang=active_lang,
            default_lang=default_lang,
            text_fr=quiz.title_fr,
            text_en=quiz.title_en,
            canonical=quiz.title,
        )
        quiz_title_fr: str | None
        quiz_title_en: str | None
        if allow:
            quiz_title_fr = resolve_localized_text(
                target_lang="fr",
                default_lang=default_lang,
                text_fr=quiz.title_fr,
                text_en=quiz.title_en,
                canonical=quiz.title,
            )
            quiz_title_en = resolve_localized_text(
                target_lang="en",
                default_lang=default_lang,
                text_fr=quiz.title_fr,
                text_en=quiz.title_en,
                canonical=quiz.title,
            )
        else:
            quiz_title_fr = display_title if default_lang == "fr" else None
            quiz_title_en = display_title if default_lang == "en" else None

        questions: list[ExamQuestionOut] = []
        for item in self._ordered_items(attempt):
            q = item.question
            prompt = resolve_localized_text(
                target_lang=active_lang,
                default_lang=default_lang,
                text_fr=q.prompt_fr,
                text_en=q.prompt_en,
                canonical=q.prompt,
            )
            options = resolve_localized_options(
                target_lang=active_lang,
                default_lang=default_lang,
                options_fr=q.options_fr,
                options_en=q.options_en,
                canonical=q.options,
            )
            if allow:
                prompt_fr = resolve_localized_text(
                    target_lang="fr",
                    default_lang=default_lang,
                    text_fr=q.prompt_fr,
                    text_en=q.prompt_en,
                    canonical=q.prompt,
                )
                prompt_en = resolve_localized_text(
                    target_lang="en",
                    default_lang=default_lang,
                    text_fr=q.prompt_fr,
                    text_en=q.prompt_en,
                    canonical=q.prompt,
                )
                options_fr_out = [
                    QuestionOptionOut.model_validate(opt)
                    for opt in resolve_localized_options(
                        target_lang="fr",
                        default_lang=default_lang,
                        options_fr=q.options_fr,
                        options_en=q.options_en,
                        canonical=q.options,
                    )
                ]
                options_en_out = [
                    QuestionOptionOut.model_validate(opt)
                    for opt in resolve_localized_options(
                        target_lang="en",
                        default_lang=default_lang,
                        options_fr=q.options_fr,
                        options_en=q.options_en,
                        canonical=q.options,
                    )
                ]
            else:
                prompt_fr = prompt if default_lang == "fr" else None
                prompt_en = prompt if default_lang == "en" else None
                options_fr_out = (
                    [QuestionOptionOut.model_validate(opt) for opt in options]
                    if default_lang == "fr"
                    else None
                )
                options_en_out = (
                    [QuestionOptionOut.model_validate(opt) for opt in options]
                    if default_lang == "en"
                    else None
                )

            questions.append(
                ExamQuestionOut(
                    id=q.id,
                    prompt=prompt,
                    prompt_fr=prompt_fr,
                    prompt_en=prompt_en,
                    code_snippet=q.code_snippet,
                    audio_url=q.audio_url,
                    audio_label=q.audio_label,
                    audio_max_plays=q.audio_max_plays,
                    audio_plays_used=item.audio_plays_used,
                    category=q.category,
                    difficulty=q.difficulty,
                    options=[QuestionOptionOut.model_validate(opt) for opt in options],
                    options_fr=options_fr_out,
                    options_en=options_en_out,
                    selected_index=item.selected_index,
                )
            )
        return AttemptSessionOut(
            id=attempt.id,
            quiz_id=quiz.id,
            quiz_title=display_title,
            quiz_title_fr=quiz_title_fr,
            quiz_title_en=quiz_title_en,
            quiz_kind=quiz.quiz_kind,
            exam_language=quiz.exam_language,
            language_used=QuizLanguage(stored_lang if allow else default_lang),
            allow_student_language_choice=allow,
            status=attempt.status,
            started_at=ensure_utc(attempt.started_at),
            deadline_at=ensure_utc(attempt.deadline_at),
            duration_seconds=quiz.duration_seconds,
            questions=questions,
        )

    def to_result_out(
        self, attempt: Attempt, *, requested_lang: LanguageLiteral | None = None
    ) -> AttemptResultOut:
        quiz = attempt.quiz
        default_lang = normalize_lang_code(quiz.exam_language)
        allow = bool(quiz.allow_student_language_choice)
        stored_lang = normalize_lang_code(
            getattr(attempt, "language_used", default_lang), default=default_lang
        )
        display_lang = resolve_requested_language(
            default_lang, allow, requested_lang if requested_lang is not None else stored_lang
        )

        display_title = resolve_localized_text(
            target_lang=display_lang,
            default_lang=default_lang,
            text_fr=quiz.title_fr,
            text_en=quiz.title_en,
            canonical=quiz.title,
        )
        if allow:
            quiz_title_fr = resolve_localized_text(
                target_lang="fr",
                default_lang=default_lang,
                text_fr=quiz.title_fr,
                text_en=quiz.title_en,
                canonical=quiz.title,
            )
            quiz_title_en = resolve_localized_text(
                target_lang="en",
                default_lang=default_lang,
                text_fr=quiz.title_fr,
                text_en=quiz.title_en,
                canonical=quiz.title,
            )
        else:
            quiz_title_fr = display_title if default_lang == "fr" else None
            quiz_title_en = display_title if default_lang == "en" else None

        ordered_items = self._ordered_items(attempt)

        # Prefer persisted points_earned captured at finalization so historical
        # copies stay immutable even if quiz scoring parameters ever change.
        fallback_points: list[float] | None = None
        if any(item.points_earned is None for item in ordered_items):
            breakdown = calculate_weighted_score(
                [
                    ScoredAnswerInput(
                        selected_index=item.selected_index,
                        correct_index=item.question.correct_index,
                        difficulty=item.question.difficulty.value,
                    )
                    for item in ordered_items
                ],
                ScoringRule(
                    points_correct=quiz.points_correct,
                    points_wrong=quiz.points_wrong,
                    points_empty=quiz.points_empty,
                ),
            )
            fallback_points = breakdown.per_item_points

        corrections: list[CorrectionItemOut] = []
        for idx, item in enumerate(ordered_items):
            q = item.question
            points = (
                item.points_earned
                if item.points_earned is not None
                else (fallback_points[idx] if fallback_points is not None else 0.0)
            )
            prompt = resolve_localized_text(
                target_lang=display_lang,
                default_lang=default_lang,
                text_fr=q.prompt_fr,
                text_en=q.prompt_en,
                canonical=q.prompt,
            )
            options = resolve_localized_options(
                target_lang=display_lang,
                default_lang=default_lang,
                options_fr=q.options_fr,
                options_en=q.options_en,
                canonical=q.options,
            )
            explanation = resolve_localized_optional_text(
                target_lang=display_lang,
                default_lang=default_lang,
                text_fr=q.explanation_fr,
                text_en=q.explanation_en,
                canonical=q.explanation,
            )
            if allow:
                prompt_fr = resolve_localized_text(
                    target_lang="fr",
                    default_lang=default_lang,
                    text_fr=q.prompt_fr,
                    text_en=q.prompt_en,
                    canonical=q.prompt,
                )
                prompt_en = resolve_localized_text(
                    target_lang="en",
                    default_lang=default_lang,
                    text_fr=q.prompt_fr,
                    text_en=q.prompt_en,
                    canonical=q.prompt,
                )
                options_fr_out = [
                    QuestionOptionOut.model_validate(opt)
                    for opt in resolve_localized_options(
                        target_lang="fr",
                        default_lang=default_lang,
                        options_fr=q.options_fr,
                        options_en=q.options_en,
                        canonical=q.options,
                    )
                ]
                options_en_out = [
                    QuestionOptionOut.model_validate(opt)
                    for opt in resolve_localized_options(
                        target_lang="en",
                        default_lang=default_lang,
                        options_fr=q.options_fr,
                        options_en=q.options_en,
                        canonical=q.options,
                    )
                ]
                explanation_fr = resolve_localized_optional_text(
                    target_lang="fr",
                    default_lang=default_lang,
                    text_fr=q.explanation_fr,
                    text_en=q.explanation_en,
                    canonical=q.explanation,
                )
                explanation_en = resolve_localized_optional_text(
                    target_lang="en",
                    default_lang=default_lang,
                    text_fr=q.explanation_fr,
                    text_en=q.explanation_en,
                    canonical=q.explanation,
                )
            else:
                prompt_fr = prompt if default_lang == "fr" else None
                prompt_en = prompt if default_lang == "en" else None
                options_fr_out = (
                    [QuestionOptionOut.model_validate(opt) for opt in options]
                    if default_lang == "fr"
                    else None
                )
                options_en_out = (
                    [QuestionOptionOut.model_validate(opt) for opt in options]
                    if default_lang == "en"
                    else None
                )
                explanation_fr = explanation if default_lang == "fr" else None
                explanation_en = explanation if default_lang == "en" else None

            corrections.append(
                CorrectionItemOut(
                    question_id=q.id,
                    prompt=prompt,
                    prompt_fr=prompt_fr,
                    prompt_en=prompt_en,
                    audio_url=q.audio_url,
                    audio_label=q.audio_label,
                    audio_max_plays=q.audio_max_plays,
                    difficulty=q.difficulty,
                    options=[QuestionOptionOut.model_validate(opt) for opt in options],
                    options_fr=options_fr_out,
                    options_en=options_en_out,
                    selected_index=item.selected_index,
                    correct_index=q.correct_index,
                    points_earned=points,
                    explanation=explanation,
                    explanation_fr=explanation_fr,
                    explanation_en=explanation_en,
                )
            )

        return AttemptResultOut(
            id=attempt.id,
            quiz_id=quiz.id,
            quiz_title=display_title,
            quiz_title_fr=quiz_title_fr,
            quiz_title_en=quiz_title_en,
            quiz_kind=quiz.quiz_kind,
            scheduled_date=quiz.scheduled_date,
            exam_language=quiz.exam_language,
            language_used=QuizLanguage(stored_lang if allow else default_lang),
            allow_student_language_choice=allow,
            student_name=attempt.student.name if attempt.student else "Étudiant",
            status=attempt.status,
            started_at=ensure_utc(attempt.started_at),
            submitted_at=ensure_utc(attempt.submitted_at) if attempt.submitted_at else None,
            elapsed_seconds=attempt.elapsed_seconds,
            score=attempt.score,
            correct_count=attempt.correct_count,
            wrong_count=attempt.wrong_count,
            empty_count=attempt.empty_count,
            points_correct=quiz.points_correct,
            points_wrong=quiz.points_wrong,
            points_empty=quiz.points_empty,
            corrections=corrections,
        )

    def _finalize(self, attempt: Attempt, *, force_expired: bool) -> None:
        quiz = attempt.quiz
        now = datetime.now(UTC)
        expired = force_expired or is_attempt_expired(
            attempt.deadline_at, quiz.network_margin_seconds, now=now
        )
        target_status = AttemptStatus.EXPIRED if expired else AttemptStatus.SUBMITTED
        if not can_transition_attempt(attempt.status.value, target_status.value):
            return

        ordered_items = self._ordered_items(attempt)
        scored_inputs = [
            ScoredAnswerInput(
                selected_index=item.selected_index,
                correct_index=item.question.correct_index,
                difficulty=item.question.difficulty.value,
            )
            for item in ordered_items
        ]
        breakdown = calculate_weighted_score(
            scored_inputs,
            ScoringRule(
                points_correct=quiz.points_correct,
                points_wrong=quiz.points_wrong,
                points_empty=quiz.points_empty,
            ),
        )

        for item, earned in zip(ordered_items, breakdown.per_item_points, strict=True):
            item.points_earned = earned

        attempt.status = target_status
        attempt.submitted_at = now
        attempt.elapsed_seconds = compute_elapsed_seconds(
            attempt.started_at,
            quiz.duration_seconds,
            quiz.network_margin_seconds,
            now=now,
        )
        attempt.score = breakdown.score
        attempt.correct_count = breakdown.correct_count
        attempt.wrong_count = breakdown.wrong_count
        attempt.empty_count = breakdown.empty_count
        self.db.commit()

    def start_or_resume(
        self,
        quiz_id: int,
        student: User,
        *,
        lang: LanguageLiteral | None = None,
    ) -> tuple[AttemptSessionOut, bool]:
        """Start a new timed attempt (created=True) or resume an active one (created=False)."""
        quiz = self.quizzes.get_with_questions(quiz_id)
        if quiz is None or quiz.status != QuizStatus.PUBLISHED:
            raise NotFoundError("Quiz publié introuvable.")

        active_lang = resolve_requested_language(
            quiz.exam_language, quiz.allow_student_language_choice, lang
        )
        is_official = quiz.quiz_kind != QuizKind.DAILY
        existing_attempts = self.attempts.list_by_quiz_and_student(quiz.id, student.id)
        in_progress = next(
            (a for a in existing_attempts if a.status == AttemptStatus.IN_PROGRESS),
            None,
        )

        if in_progress is not None:
            if is_attempt_expired(in_progress.deadline_at, quiz.network_margin_seconds):
                self._finalize(in_progress, force_expired=True)
            else:
                if (
                    lang is not None
                    and quiz.allow_student_language_choice
                    and normalize_lang_code(in_progress.language_used) != active_lang
                ):
                    in_progress.language_used = QuizLanguage(active_lang)
                    self.db.commit()
                return self._to_session_out(in_progress, requested_lang=active_lang), False

        if is_official and existing_attempts:
            raise ConflictError("Vous avez déjà effectué votre tentative officielle pour ce quiz.")

        total_quota = quiz.quota_easy + quiz.quota_medium + quiz.quota_hard
        if total_quota < 1:
            raise BadRequestError(
                "Les quotas de difficulté de ce quiz sont vides : impossible de tirer des questions."
            )

        drawn = select_questions_by_quota(
            quiz.questions,
            get_difficulty=lambda q: q.difficulty.value,
            quotas={
                "EASY": quiz.quota_easy,
                "MEDIUM": quiz.quota_medium,
                "HARD": quiz.quota_hard,
            },
        )
        if len(drawn) < total_quota:
            raise BadRequestError(
                "La banque de questions ne permet pas de satisfaire les quotas définis pour ce quiz."
            )

        started_at = datetime.now(UTC)
        deadline_at = started_at + timedelta(seconds=quiz.duration_seconds)

        attempt = Attempt(
            quiz_id=quiz.id,
            student_id=student.id,
            is_official=is_official,
            language_used=QuizLanguage(active_lang),
            status=AttemptStatus.IN_PROGRESS,
            started_at=started_at,
            deadline_at=deadline_at,
            submitted_at=None,
            elapsed_seconds=0,
            score=0.0,
            correct_count=0,
            wrong_count=0,
            empty_count=len(drawn),
            items=[
                AttemptItem(
                    question_id=question.id,
                    position=position,
                    selected_index=None,
                    points_earned=None,
                )
                for position, question in enumerate(drawn)
            ],
        )

        try:
            self.attempts.create(attempt)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            concurrent = self.attempts.list_by_quiz_and_student(quiz.id, student.id)
            active = next(
                (a for a in concurrent if a.status == AttemptStatus.IN_PROGRESS),
                None,
            )
            if active is not None and not is_attempt_expired(
                active.deadline_at, quiz.network_margin_seconds
            ):
                return self._to_session_out(active, requested_lang=active_lang), False
            raise ConflictError(
                "Vous avez déjà effectué votre tentative officielle pour ce quiz."
            ) from exc

        loaded = self.attempts.get_by_id(attempt.id)
        if loaded is None:
            raise AppError(status_code=500, detail="Impossible de charger la tentative créée.")
        return self._to_session_out(loaded, requested_lang=active_lang), True

    def get_attempt(
        self,
        attempt_id: int,
        user: User,
        *,
        lang: LanguageLiteral | None = None,
    ) -> AttemptSessionOut:
        attempt = self.attempts.get_by_id(attempt_id)
        if attempt is None:
            raise NotFoundError("Tentative introuvable.")
        self._assert_read_access(attempt, user)

        if attempt.status == AttemptStatus.IN_PROGRESS and is_attempt_expired(
            attempt.deadline_at, attempt.quiz.network_margin_seconds
        ):
            self._finalize(attempt, force_expired=True)
        elif (
            user.role == UserRole.STUDENT
            and attempt.status == AttemptStatus.IN_PROGRESS
            and lang is not None
            and attempt.quiz.allow_student_language_choice
        ):
            resolved = resolve_requested_language(
                attempt.quiz.exam_language,
                attempt.quiz.allow_student_language_choice,
                lang,
            )
            if normalize_lang_code(attempt.language_used) != resolved:
                attempt.language_used = QuizLanguage(resolved)
                self.db.commit()

        return self._to_session_out(attempt, requested_lang=lang)

    def save_draft_answer(self, attempt_id: int, payload: DraftAnswerIn, student: User) -> None:
        attempt = self.attempts.get_by_id_for_update(attempt_id)
        if attempt is None:
            raise NotFoundError("Tentative introuvable.")
        self._assert_student_owner(attempt, student)
        if attempt.status != AttemptStatus.IN_PROGRESS:
            raise ConflictError("Tentative déjà scellée.")
        if is_attempt_expired(attempt.deadline_at, attempt.quiz.network_margin_seconds):
            self._finalize(attempt, force_expired=True)
            raise ConflictError("Délai dépassé : la tentative a été clôturée.")

        item = next((i for i in attempt.items if i.question_id == payload.question_id), None)
        if item is None:
            raise BadRequestError("Question absente de cette tentative.")

        if payload.selected_index is not None:
            option_count = len(item.question.options)
            if payload.selected_index < 1 or payload.selected_index > option_count:
                raise BadRequestError(f"Indice de réponse invalide (attendu : 1 à {option_count}).")

        item.selected_index = payload.selected_index
        self.db.commit()

    def submit_attempt(self, attempt_id: int, student: User) -> AttemptResultOut:
        attempt = self.attempts.get_by_id_for_update(attempt_id)
        if attempt is None:
            raise NotFoundError("Tentative introuvable.")
        self._assert_student_owner(attempt, student)
        if attempt.status != AttemptStatus.IN_PROGRESS:
            raise ConflictError("Cette tentative a déjà été soumise.")

        self._finalize(attempt, force_expired=False)
        return self.to_result_out(attempt)

    def record_audio_play(self, attempt_id: int, question_id: int, student: User) -> AudioPlayOut:
        """Atomically record one audio playback and reject with 409 once quota is exhausted."""
        attempt = self.attempts.get_by_id_for_update(attempt_id)
        if attempt is None:
            raise NotFoundError("Tentative introuvable.")
        self._assert_student_owner(attempt, student)
        if attempt.status != AttemptStatus.IN_PROGRESS:
            raise ConflictError("Tentative déjà scellée.")
        if is_attempt_expired(attempt.deadline_at, attempt.quiz.network_margin_seconds):
            self._finalize(attempt, force_expired=True)
            raise ConflictError("Délai dépassé : la tentative a été clôturée.")

        item = next((i for i in attempt.items if i.question_id == question_id), None)
        if item is None:
            raise BadRequestError("Question absente de cette tentative.")
        if not item.question.audio_url:
            raise BadRequestError("Cette question ne comporte pas d’extrait audio.")

        max_plays = item.question.audio_max_plays
        if max_plays is not None and max_plays > 0 and item.audio_plays_used >= max_plays:
            raise ConflictError("Nombre maximal d’écoutes atteint pour cette question.")

        item.audio_plays_used += 1
        self.db.commit()
        remaining = (
            max(0, max_plays - item.audio_plays_used)
            if max_plays is not None and max_plays > 0
            else None
        )
        return AudioPlayOut(
            plays_used=item.audio_plays_used,
            max_plays=max_plays,
            remaining=remaining,
        )

    def get_result(
        self,
        attempt_id: int,
        user: User,
        *,
        lang: LanguageLiteral | None = None,
    ) -> AttemptResultOut:
        attempt = self.attempts.get_by_id(attempt_id)
        if attempt is None:
            raise NotFoundError("Tentative introuvable.")
        self._assert_read_access(attempt, user)
        if attempt.status == AttemptStatus.IN_PROGRESS:
            raise ConflictError("Le corrigé reste verrouillé tant que l’épreuve est en cours.")
        return self.to_result_out(attempt, requested_lang=lang)

    def list_my_history(self, student: User) -> list[AttemptResultOut]:
        attempts = self.attempts.list_finished_by_student(student.id)
        return [self.to_result_out(a) for a in attempts]

    def list_quiz_attempts(
        self, quiz_id: int, teacher: User, *, include_in_progress: bool = False
    ) -> list[AttemptResultOut]:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        if quiz.created_by != teacher.id:
            raise ForbiddenError("Accès interdit aux copies de ce quiz.")
        attempts = self.attempts.list_by_quiz(quiz_id, include_in_progress=include_in_progress)
        return [self.to_result_out(a) for a in attempts]

    def list_teacher_attempts(
        self,
        teacher: User,
        kind: str = "ALL",
        *,
        include_in_progress: bool = False,
    ) -> list[AttemptResultOut]:
        quiz_kind: QuizKind | None = None
        if kind == "DAILY":
            quiz_kind = QuizKind.DAILY
        elif kind == "OFFICIAL":
            quiz_kind = QuizKind.OFFICIAL
        attempts = self.attempts.list_for_teacher(
            teacher.id,
            quiz_kind=quiz_kind,
            include_in_progress=include_in_progress,
        )
        return [self.to_result_out(a) for a in attempts]
