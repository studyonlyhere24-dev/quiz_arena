from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.models.attempt import AttemptStatus
from app.models.question import Question
from app.models.quiz import Quiz, QuizKind, QuizStatus
from app.models.user import User, UserRole
from app.repositories.attempt_repository import AttemptRepository
from app.repositories.question_repository import QuestionRepository
from app.repositories.quiz_repository import QuizRepository
from app.schemas.question import QuestionCreateIn, QuestionUpdateIn, TeacherQuestionOut
from app.schemas.quiz import QuizCreateIn, QuizOut, QuizUpdateIn
from app.services.bilingual import (
    LanguageLiteral,
    build_quiz_publish_warnings,
    is_question_translated,
    normalize_bilingual_options,
    normalize_lang_code,
    resolve_localized_optional_text,
    resolve_localized_text,
    resolve_requested_language,
    secondary_language,
)
from app.services.cloudinary_service import CloudinaryService, validate_cloudinary_audio_url
from app.services.import_parser import validate_question_candidate
from app.services.notification_service import NotificationService


class QuizService:
    """Business logic for teacher quiz authoring, locking, publication, and catalog reads."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings
        self.quizzes = QuizRepository(db)
        self.questions = QuestionRepository(db)
        self.attempts = AttemptRepository(db)

    def _assert_teacher_owns_quiz(self, quiz: Quiz, user: User) -> None:
        if quiz.created_by != user.id:
            raise ForbiddenError("Vous ne pouvez modifier que vos propres quiz.")

    def assert_teacher_owns_quiz_id(self, quiz_id: int, user: User) -> Quiz:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, user)
        return quiz

    def _is_question_translation_complete(self, quiz: Quiz, question: Question) -> bool:
        if not quiz.allow_student_language_choice:
            return True
        default_lang = normalize_lang_code(quiz.exam_language)
        sec = secondary_language(default_lang)
        return is_question_translated(
            target_lang=sec,
            default_lang=default_lang,
            prompt_fr=question.prompt_fr,
            prompt_en=question.prompt_en,
            options_fr=question.options_fr,
            options_en=question.options_en,
            canonical_options=question.options,
        )

    def _to_teacher_question_out(self, quiz: Quiz, question: Question) -> TeacherQuestionOut:
        out = TeacherQuestionOut.model_validate(question)
        return out.model_copy(
            update={
                "is_translation_complete": self._is_question_translation_complete(quiz, question)
            }
        )

    def _sync_quiz_bilingual_fields(self, quiz: Quiz) -> None:
        default_lang = normalize_lang_code(quiz.exam_language)
        title_fr = (quiz.title_fr or "").strip() or None
        title_en = (quiz.title_en or "").strip() or None
        desc_fr = (quiz.description_fr or "").strip() or None
        desc_en = (quiz.description_en or "").strip() or None

        if default_lang == "fr":
            if title_fr is None and (quiz.title or "").strip():
                title_fr = quiz.title.strip()
            quiz.title = title_fr or title_en or quiz.title
            if desc_fr is None and (quiz.description or "").strip():
                desc_fr = quiz.description.strip()
            quiz.description = desc_fr or desc_en or ""
        else:
            if title_en is None and (quiz.title or "").strip():
                title_en = quiz.title.strip()
            quiz.title = title_en or title_fr or quiz.title
            if desc_en is None and (quiz.description or "").strip():
                desc_en = quiz.description.strip()
            quiz.description = desc_en or desc_fr or ""

        quiz.title_fr = title_fr
        quiz.title_en = title_en
        quiz.description_fr = desc_fr
        quiz.description_en = desc_en

    def _build_quiz_out(
        self,
        quiz: Quiz,
        *,
        user: User,
        question_count: int,
        attempt_count: int,
        user_attempts: list[object],
        untranslated_question_count: int = 0,
        lang: LanguageLiteral | None = None,
        include_warnings: bool = False,
    ) -> QuizOut:
        in_progress = next(
            (a for a in user_attempts if a.status == AttemptStatus.IN_PROGRESS),
            None,
        )
        latest_finished = next(
            (a for a in user_attempts if a.status != AttemptStatus.IN_PROGRESS),
            None,
        )
        primary = in_progress or latest_finished
        finished_count = sum(1 for a in user_attempts if a.status != AttemptStatus.IN_PROGRESS)

        default_lang = normalize_lang_code(quiz.exam_language)
        allow = bool(quiz.allow_student_language_choice)
        is_teacher = user.role == UserRole.TEACHER

        if is_teacher:
            display_title = quiz.title
            display_description = quiz.description
            title_fr = quiz.title_fr
            title_en = quiz.title_en
            description_fr = quiz.description_fr
            description_en = quiz.description_en
        else:
            active_lang = resolve_requested_language(default_lang, allow, lang)
            display_title = resolve_localized_text(
                target_lang=active_lang,
                default_lang=default_lang,
                text_fr=quiz.title_fr,
                text_en=quiz.title_en,
                canonical=quiz.title,
            )
            display_description = resolve_localized_text(
                target_lang=active_lang,
                default_lang=default_lang,
                text_fr=quiz.description_fr,
                text_en=quiz.description_en,
                canonical=quiz.description,
            )
            if allow:
                title_fr = resolve_localized_text(
                    target_lang="fr",
                    default_lang=default_lang,
                    text_fr=quiz.title_fr,
                    text_en=quiz.title_en,
                    canonical=quiz.title,
                )
                title_en = resolve_localized_text(
                    target_lang="en",
                    default_lang=default_lang,
                    text_fr=quiz.title_fr,
                    text_en=quiz.title_en,
                    canonical=quiz.title,
                )
                description_fr = resolve_localized_optional_text(
                    target_lang="fr",
                    default_lang=default_lang,
                    text_fr=quiz.description_fr,
                    text_en=quiz.description_en,
                    canonical=quiz.description,
                )
                description_en = resolve_localized_optional_text(
                    target_lang="en",
                    default_lang=default_lang,
                    text_fr=quiz.description_fr,
                    text_en=quiz.description_en,
                    canonical=quiz.description,
                )
            else:
                title_fr = display_title if default_lang == "fr" else None
                title_en = display_title if default_lang == "en" else None
                description_fr = display_description if default_lang == "fr" else None
                description_en = display_description if default_lang == "en" else None

        publish_warnings = (
            build_quiz_publish_warnings(
                default_lang=default_lang,
                allow_bilingual=allow,
                title_fr=quiz.title_fr,
                title_en=quiz.title_en,
                untranslated_question_count=untranslated_question_count,
            )
            if include_warnings and is_teacher
            else []
        )

        return QuizOut(
            id=quiz.id,
            title=display_title,
            title_fr=title_fr,
            title_en=title_en,
            description=display_description,
            description_fr=description_fr,
            description_en=description_en,
            category=quiz.category,
            status=quiz.status,
            quiz_kind=quiz.quiz_kind,
            scheduled_date=quiz.scheduled_date,
            exam_language=quiz.exam_language,
            allow_student_language_choice=allow,
            duration_seconds=quiz.duration_seconds,
            network_margin_seconds=quiz.network_margin_seconds,
            points_correct=quiz.points_correct,
            points_wrong=quiz.points_wrong,
            points_empty=quiz.points_empty,
            quota_easy=quiz.quota_easy,
            quota_medium=quiz.quota_medium,
            quota_hard=quiz.quota_hard,
            created_by=quiz.created_by,
            created_at=quiz.created_at,
            question_count=question_count,
            attempt_count=attempt_count,
            locked=attempt_count > 0,
            untranslated_question_count=untranslated_question_count if is_teacher else 0,
            publish_warnings=publish_warnings,
            user_attempt_id=primary.id if primary is not None else None,
            user_attempt_status=primary.status.value if primary is not None else None,
            user_attempt_count=finished_count,
            user_latest_score=latest_finished.score if latest_finished is not None else None,
        )

    def format_quizzes(
        self,
        quizzes: list[Quiz],
        user: User,
        *,
        lang: LanguageLiteral | None = None,
        include_warnings: bool = False,
    ) -> list[QuizOut]:
        quiz_ids = [quiz.id for quiz in quizzes]
        q_counts = self.quizzes.count_questions_by_quiz_ids(quiz_ids)
        a_counts = self.quizzes.count_attempts_by_quiz_ids(quiz_ids)
        user_attempts_map = self.attempts.list_user_attempts_for_quizzes(user.id, quiz_ids)

        untranslated_map: dict[int, int] = {}
        if user.role == UserRole.TEACHER:
            bilingual_quizzes = [q for q in quizzes if q.allow_student_language_choice]
            if bilingual_quizzes:
                questions_by_quiz = self.questions.list_by_quiz_ids(
                    [q.id for q in bilingual_quizzes]
                )
                for quiz in bilingual_quizzes:
                    quiz_questions = questions_by_quiz.get(quiz.id, [])
                    untranslated_map[quiz.id] = sum(
                        1
                        for item in quiz_questions
                        if not self._is_question_translation_complete(quiz, item)
                    )

        return [
            self._build_quiz_out(
                quiz,
                user=user,
                question_count=q_counts.get(quiz.id, 0),
                attempt_count=a_counts.get(quiz.id, 0),
                user_attempts=user_attempts_map.get(quiz.id, []),
                untranslated_question_count=untranslated_map.get(quiz.id, 0),
                lang=lang,
                include_warnings=include_warnings,
            )
            for quiz in quizzes
        ]

    def list_quizzes(self, user: User, *, lang: LanguageLiteral | None = None) -> list[QuizOut]:
        if user.role == UserRole.TEACHER:
            quizzes = self.quizzes.list_for_teacher(teacher_id=user.id)
        else:
            quizzes = self.quizzes.list_published()
        return self.format_quizzes(quizzes, user, lang=lang)

    def get_quiz(self, quiz_id: int, user: User, *, lang: LanguageLiteral | None = None) -> QuizOut:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        if user.role != UserRole.TEACHER and quiz.status != QuizStatus.PUBLISHED:
            raise ForbiddenError("Ce quiz n’est pas encore publié.")
        if user.role == UserRole.TEACHER and quiz.created_by != user.id:
            raise ForbiddenError("Vous n’avez pas accès à ce quiz.")
        return self.format_quizzes(
            [quiz], user, lang=lang, include_warnings=(user.role == UserRole.TEACHER)
        )[0]

    def create_quiz(self, payload: QuizCreateIn, teacher: User) -> QuizOut:
        default_duration = 240 if payload.quiz_kind == QuizKind.DAILY else 600
        default_title = (
            "Nouveau test quotidien" if payload.quiz_kind == QuizKind.DAILY else "Nouveau quiz"
        )
        scheduled_date = payload.scheduled_date
        if scheduled_date is None and payload.quiz_kind == QuizKind.DAILY:
            scheduled_date = datetime.now(UTC).date().isoformat()

        default_lang = payload.exam_language.value
        title_fr = payload.title_fr or None
        title_en = payload.title_en or None
        desc_fr = payload.description_fr or None
        desc_en = payload.description_en or None
        canonical_title = (
            (title_fr if default_lang == "fr" else title_en) or payload.title or default_title
        )
        canonical_desc = (desc_fr if default_lang == "fr" else desc_en) or payload.description or ""

        quiz = Quiz(
            title=canonical_title,
            title_fr=(
                title_fr
                if title_fr is not None
                else (canonical_title if default_lang == "fr" else None)
            ),
            title_en=(
                title_en
                if title_en is not None
                else (canonical_title if default_lang == "en" else None)
            ),
            description=canonical_desc,
            description_fr=(
                desc_fr
                if desc_fr is not None
                else ((canonical_desc or None) if default_lang == "fr" else None)
            ),
            description_en=(
                desc_en
                if desc_en is not None
                else ((canonical_desc or None) if default_lang == "en" else None)
            ),
            category=payload.category or "Général",
            status=QuizStatus.DRAFT,
            quiz_kind=payload.quiz_kind,
            scheduled_date=scheduled_date,
            exam_language=payload.exam_language,
            allow_student_language_choice=payload.allow_student_language_choice,
            duration_seconds=payload.duration_seconds or default_duration,
            network_margin_seconds=payload.network_margin_seconds,
            points_correct=payload.points_correct,
            points_wrong=payload.points_wrong,
            points_empty=payload.points_empty,
            quota_easy=payload.quota_easy,
            quota_medium=payload.quota_medium,
            quota_hard=payload.quota_hard,
            created_by=teacher.id,
        )
        self.quizzes.create(quiz)
        self.db.commit()
        return self.format_quizzes([quiz], teacher, include_warnings=True)[0]

    def update_quiz(self, quiz_id: int, payload: QuizUpdateIn, teacher: User) -> QuizOut:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)
        if self.quizzes.has_attempts(quiz.id):
            raise ConflictError(
                "Ce quiz possède déjà des tentatives : ses paramètres sont verrouillés."
            )

        updates = payload.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            setattr(quiz, field_name, value)

        default_lang = normalize_lang_code(quiz.exam_language)
        if "title" in updates and f"title_{default_lang}" not in updates:
            setattr(quiz, f"title_{default_lang}", (updates["title"] or "").strip() or None)
        if "description" in updates and f"description_{default_lang}" not in updates:
            setattr(
                quiz, f"description_{default_lang}", (updates["description"] or "").strip() or None
            )
        self._sync_quiz_bilingual_fields(quiz)

        self.db.commit()
        self.db.refresh(quiz)
        return self.format_quizzes([quiz], teacher, include_warnings=True)[0]

    def duplicate_quiz(self, quiz_id: int, teacher: User) -> QuizOut:
        source = self.quizzes.get_with_questions(quiz_id)
        if source is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(source, teacher)

        copy = Quiz(
            title=f"{source.title[:192]} (copie)",
            title_fr=f"{source.title_fr[:192]} (copie)" if source.title_fr else None,
            title_en=f"{source.title_en[:193]} (copy)" if source.title_en else None,
            description=source.description,
            description_fr=source.description_fr,
            description_en=source.description_en,
            category=source.category,
            status=QuizStatus.DRAFT,
            quiz_kind=source.quiz_kind,
            scheduled_date=source.scheduled_date,
            exam_language=source.exam_language,
            allow_student_language_choice=source.allow_student_language_choice,
            duration_seconds=source.duration_seconds,
            network_margin_seconds=source.network_margin_seconds,
            points_correct=source.points_correct,
            points_wrong=source.points_wrong,
            points_empty=source.points_empty,
            quota_easy=source.quota_easy,
            quota_medium=source.quota_medium,
            quota_hard=source.quota_hard,
            created_by=teacher.id,
        )
        self.quizzes.create(copy)

        cloned_questions = [
            Question(
                quiz_id=copy.id,
                prompt=q.prompt,
                prompt_fr=q.prompt_fr,
                prompt_en=q.prompt_en,
                code_snippet=q.code_snippet,
                category=q.category,
                difficulty=q.difficulty,
                options=[dict(opt) for opt in q.options],
                options_fr=[dict(opt) for opt in q.options_fr] if q.options_fr else None,
                options_en=[dict(opt) for opt in q.options_en] if q.options_en else None,
                correct_index=q.correct_index,
                explanation=q.explanation,
                explanation_fr=q.explanation_fr,
                explanation_en=q.explanation_en,
                audio_url=q.audio_url,
                # Do not clone audio_public_id so deleting the copy never destroys the source asset.
                audio_public_id=None,
                audio_label=q.audio_label,
                audio_max_plays=q.audio_max_plays,
            )
            for q in source.questions
        ]
        if cloned_questions:
            self.questions.bulk_create(cloned_questions)

        self.db.commit()
        return self.format_quizzes([copy], teacher, include_warnings=True)[0]

    def publish_quiz(self, quiz_id: int, teacher: User) -> QuizOut:
        quiz = self.quizzes.get_with_questions(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)

        needed_total = quiz.quota_easy + quiz.quota_medium + quiz.quota_hard
        if needed_total < 1:
            raise BadRequestError("Définissez au moins un quota positif avant de publier ce quiz.")

        counts_by_diff = {"EASY": 0, "MEDIUM": 0, "HARD": 0}
        for question in quiz.questions:
            counts_by_diff[question.difficulty.value] += 1

        required_by_diff = {
            "EASY": quiz.quota_easy,
            "MEDIUM": quiz.quota_medium,
            "HARD": quiz.quota_hard,
        }
        missing = [
            f"{diff} ({counts_by_diff[diff]}/{req})"
            for diff, req in required_by_diff.items()
            if counts_by_diff[diff] < req
        ]
        if missing:
            raise BadRequestError(
                "Banque insuffisante pour respecter les quotas : " + ", ".join(missing) + "."
            )

        was_published = quiz.status == QuizStatus.PUBLISHED
        quiz.status = QuizStatus.PUBLISHED
        if not was_published:
            NotificationService(self.db).notify_students_on_publish(quiz)
        self.db.commit()
        self.db.refresh(quiz)
        return self.format_quizzes([quiz], teacher, include_warnings=True)[0]

    def delete_quiz(self, quiz_id: int, teacher: User) -> None:
        quiz = self.quizzes.get_with_questions(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)
        if self.quizzes.has_attempts(quiz.id):
            raise ConflictError("Impossible de supprimer un quiz ayant déjà des tentatives.")
        public_ids = [q.audio_public_id for q in quiz.questions if q.audio_public_id]
        self.quizzes.delete(quiz)
        self.db.commit()
        if public_ids:
            cloudinary = CloudinaryService(self.settings or get_settings())
            for public_id in public_ids:
                cloudinary.delete_audio(public_id)

    def list_questions(self, quiz_id: int, teacher: User) -> list[TeacherQuestionOut]:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)
        questions = self.questions.list_by_quiz(quiz_id)
        return [self._to_teacher_question_out(quiz, q) for q in questions]

    def create_question(
        self, quiz_id: int, payload: QuestionCreateIn, teacher: User
    ) -> TeacherQuestionOut:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)
        if self.quizzes.has_attempts(quiz.id):
            raise ConflictError("Quiz verrouillé : tentatives existantes.")

        raw_options = [
            opt.get("text", "") if isinstance(opt, dict) else opt for opt in payload.options
        ]
        candidate, error_reason = validate_question_candidate(
            {
                "prompt": payload.prompt,
                "category": payload.category or quiz.category,
                "difficulty": payload.difficulty.value,
                "options": raw_options,
                "correct_index": payload.correct_index,
                "explanation": payload.explanation,
            },
            fallback_category=quiz.category,
        )
        if candidate is None:
            raise BadRequestError(error_reason or "Question invalide.")

        options_fr_norm, err_fr = normalize_bilingual_options(payload.options_fr)
        if err_fr is not None:
            raise BadRequestError(f"Options FR : {err_fr}")
        options_en_norm, err_en = normalize_bilingual_options(payload.options_en)
        if err_en is not None:
            raise BadRequestError(f"Options EN : {err_en}")

        default_lang = normalize_lang_code(quiz.exam_language)
        canonical_options = [
            {"index": idx + 1, "text": text} for idx, text in enumerate(candidate.options)
        ]

        prompt_fr = (payload.prompt_fr or "").strip() or (
            candidate.prompt if default_lang == "fr" else None
        )
        prompt_en = (payload.prompt_en or "").strip() or (
            candidate.prompt if default_lang == "en" else None
        )
        options_fr = options_fr_norm or (
            [dict(opt) for opt in canonical_options] if default_lang == "fr" else None
        )
        options_en = options_en_norm or (
            [dict(opt) for opt in canonical_options] if default_lang == "en" else None
        )
        explanation_fr = (payload.explanation_fr or "").strip() or (
            candidate.explanation if default_lang == "fr" else None
        )
        explanation_en = (payload.explanation_en or "").strip() or (
            candidate.explanation if default_lang == "en" else None
        )

        audio_url, audio_public_id = validate_cloudinary_audio_url(payload.audio_url)
        audio_label = (payload.audio_label or "").strip() or None if audio_url else None
        audio_max_plays = payload.audio_max_plays if audio_url else None

        created = self.questions.create(
            Question(
                quiz_id=quiz.id,
                prompt=candidate.prompt,
                prompt_fr=prompt_fr,
                prompt_en=prompt_en,
                code_snippet=payload.code_snippet or None,
                category=candidate.category,
                difficulty=candidate.difficulty,
                options=canonical_options,
                options_fr=options_fr,
                options_en=options_en,
                correct_index=candidate.correct_index,
                explanation=candidate.explanation,
                explanation_fr=explanation_fr,
                explanation_en=explanation_en,
                audio_url=audio_url,
                audio_public_id=audio_public_id,
                audio_label=audio_label,
                audio_max_plays=audio_max_plays,
            )
        )
        self.db.commit()
        return self._to_teacher_question_out(quiz, created)

    def update_question(
        self,
        quiz_id: int,
        question_id: int,
        payload: QuestionUpdateIn,
        teacher: User,
    ) -> TeacherQuestionOut:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)
        if self.quizzes.has_attempts(quiz.id):
            raise ConflictError("Quiz verrouillé : tentatives existantes.")
        question = self.questions.get_by_id_and_quiz(question_id, quiz_id)
        if question is None:
            raise NotFoundError("Question introuvable.")

        updates = payload.model_dump(exclude_unset=True)
        default_lang = normalize_lang_code(quiz.exam_language)

        next_prompt_fr = (
            (updates["prompt_fr"] or "").strip() or None
            if "prompt_fr" in updates
            else question.prompt_fr
        )
        next_prompt_en = (
            (updates["prompt_en"] or "").strip() or None
            if "prompt_en" in updates
            else question.prompt_en
        )
        next_explanation_fr = (
            (updates["explanation_fr"] or "").strip() or None
            if "explanation_fr" in updates
            else question.explanation_fr
        )
        next_explanation_en = (
            (updates["explanation_en"] or "").strip() or None
            if "explanation_en" in updates
            else question.explanation_en
        )

        next_options_fr = question.options_fr
        if "options_fr" in updates:
            next_options_fr, err_fr = normalize_bilingual_options(updates["options_fr"])
            if err_fr is not None:
                raise BadRequestError(f"Options FR : {err_fr}")

        next_options_en = question.options_en
        if "options_en" in updates:
            next_options_en, err_en = normalize_bilingual_options(updates["options_en"])
            if err_en is not None:
                raise BadRequestError(f"Options EN : {err_en}")

        if "prompt" in updates and updates["prompt"] is not None:
            canonical_prompt = updates["prompt"]
            if default_lang == "fr" and "prompt_fr" not in updates:
                next_prompt_fr = canonical_prompt
            elif default_lang == "en" and "prompt_en" not in updates:
                next_prompt_en = canonical_prompt
        else:
            canonical_prompt = (
                next_prompt_fr if default_lang == "fr" else next_prompt_en
            ) or question.prompt

        if "options" in updates and updates["options"] is not None:
            raw_options = [
                opt.get("text", "") if isinstance(opt, dict) else opt for opt in updates["options"]
            ]
        elif default_lang == "fr" and "options_fr" in updates and next_options_fr:
            raw_options = [str(opt["text"]) for opt in next_options_fr]
        elif default_lang == "en" and "options_en" in updates and next_options_en:
            raw_options = [str(opt["text"]) for opt in next_options_en]
        else:
            raw_options = [opt.get("text", "") for opt in question.options]

        if "explanation" in updates:
            canonical_explanation = (updates["explanation"] or "").strip() or None
            if default_lang == "fr" and "explanation_fr" not in updates:
                next_explanation_fr = canonical_explanation
            elif default_lang == "en" and "explanation_en" not in updates:
                next_explanation_en = canonical_explanation
        else:
            canonical_explanation = (
                next_explanation_fr if default_lang == "fr" else next_explanation_en
            ) or question.explanation

        next_difficulty = updates.get("difficulty", question.difficulty)
        next_correct_index = updates.get("correct_index", question.correct_index)
        next_category = updates.get("category") or question.category

        candidate, error_reason = validate_question_candidate(
            {
                "prompt": canonical_prompt,
                "category": next_category,
                "difficulty": (
                    next_difficulty.value
                    if hasattr(next_difficulty, "value")
                    else str(next_difficulty)
                ),
                "options": raw_options,
                "correct_index": next_correct_index,
                "explanation": canonical_explanation,
            },
            fallback_category=quiz.category,
        )
        if candidate is None:
            raise BadRequestError(error_reason or "Question invalide.")

        canonical_options = [
            {"index": idx + 1, "text": text} for idx, text in enumerate(candidate.options)
        ]
        if default_lang == "fr" and "options_fr" not in updates and "options" in updates:
            next_options_fr = [dict(opt) for opt in canonical_options]
        if default_lang == "en" and "options_en" not in updates and "options" in updates:
            next_options_en = [dict(opt) for opt in canonical_options]

        question.prompt = candidate.prompt
        question.prompt_fr = next_prompt_fr
        question.prompt_en = next_prompt_en
        question.category = candidate.category
        question.difficulty = candidate.difficulty
        question.options = canonical_options
        question.options_fr = next_options_fr
        question.options_en = next_options_en
        question.correct_index = candidate.correct_index
        question.explanation = candidate.explanation
        question.explanation_fr = next_explanation_fr
        question.explanation_en = next_explanation_en

        if "code_snippet" in updates:
            question.code_snippet = (updates["code_snippet"] or "").strip() or None
        if "audio_url" in updates:
            audio_url, audio_public_id = validate_cloudinary_audio_url(updates["audio_url"])
            question.audio_url = audio_url
            question.audio_public_id = audio_public_id
            if not audio_url:
                question.audio_label = None
                question.audio_max_plays = None
        if "audio_label" in updates and question.audio_url:
            question.audio_label = (updates["audio_label"] or "").strip() or None
        if "audio_max_plays" in updates and question.audio_url:
            question.audio_max_plays = updates["audio_max_plays"]

        self.db.commit()
        self.db.refresh(question)
        return self._to_teacher_question_out(quiz, question)

    def delete_question(self, quiz_id: int, question_id: int, teacher: User) -> None:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        self._assert_teacher_owns_quiz(quiz, teacher)
        if self.quizzes.has_attempts(quiz.id):
            raise ConflictError("Quiz verrouillé : tentatives existantes.")
        question = self.questions.get_by_id_and_quiz(question_id, quiz_id)
        if question is None:
            raise NotFoundError("Question introuvable.")
        public_id = question.audio_public_id
        self.questions.delete(question)
        self.db.commit()
        if public_id:
            CloudinaryService(self.settings or get_settings()).delete_audio(public_id)
