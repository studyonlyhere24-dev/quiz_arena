from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.models.question import Question
from app.models.quiz import Quiz
from app.models.user import User
from app.repositories.question_repository import QuestionRepository
from app.repositories.quiz_repository import QuizRepository
from app.schemas.import_schema import (
    ImportReportItemOut,
    ImportReportOut,
    JsonImportIn,
)
from app.services.bilingual import normalize_lang_code
from app.services.import_parser import (
    SAMPLE_CSV_WITH_ERRORS,
    ParsedImportResult,
    parse_csv_questions,
    parse_json_question_items,
    parse_json_questions_text,
)


class ImportService:
    """In-memory sanitized question imports (dirty CSV, dirty JSON, sample, OpenTDB)."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.quizzes = QuizRepository(db)
        self.questions = QuestionRepository(db)

    def _get_editable_quiz(self, quiz_id: int, teacher: User) -> Quiz:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        if quiz.created_by != teacher.id:
            raise ForbiddenError("Vous ne pouvez importer que dans vos propres quiz.")
        if self.quizzes.has_attempts(quiz.id):
            raise ConflictError("Quiz verrouillé : tentatives existantes.")
        return quiz

    def _persist_and_format(self, quiz: Quiz, parsed: ParsedImportResult) -> ImportReportOut:
        default_lang = normalize_lang_code(quiz.exam_language)
        if parsed.accepted_questions:
            models: list[Question] = []
            for candidate in parsed.accepted_questions:
                canonical_options = [
                    {"index": idx + 1, "text": text} for idx, text in enumerate(candidate.options)
                ]
                options_fr = (
                    [
                        {"index": idx + 1, "text": text}
                        for idx, text in enumerate(candidate.options_fr)
                    ]
                    if candidate.options_fr
                    else (
                        [dict(opt) for opt in canonical_options] if default_lang == "fr" else None
                    )
                )
                options_en = (
                    [
                        {"index": idx + 1, "text": text}
                        for idx, text in enumerate(candidate.options_en)
                    ]
                    if candidate.options_en
                    else (
                        [dict(opt) for opt in canonical_options] if default_lang == "en" else None
                    )
                )
                prompt_fr = candidate.prompt_fr or (
                    candidate.prompt if default_lang == "fr" else None
                )
                prompt_en = candidate.prompt_en or (
                    candidate.prompt if default_lang == "en" else None
                )
                explanation_fr = candidate.explanation_fr or (
                    candidate.explanation if default_lang == "fr" else None
                )
                explanation_en = candidate.explanation_en or (
                    candidate.explanation if default_lang == "en" else None
                )
                models.append(
                    Question(
                        quiz_id=quiz.id,
                        prompt=candidate.prompt,
                        prompt_fr=prompt_fr,
                        prompt_en=prompt_en,
                        code_snippet=None,
                        category=candidate.category,
                        difficulty=candidate.difficulty,
                        options=canonical_options,
                        options_fr=options_fr,
                        options_en=options_en,
                        correct_index=candidate.correct_index,
                        explanation=candidate.explanation,
                        explanation_fr=explanation_fr,
                        explanation_en=explanation_en,
                    )
                )
            self.questions.bulk_create(models)
            self.db.commit()

        return ImportReportOut(
            total=parsed.total,
            accepted=parsed.accepted,
            rejected=parsed.rejected,
            items=[
                ImportReportItemOut(
                    line_number=item.line_number,
                    status=item.status,
                    preview=item.preview,
                    reason=item.reason,
                )
                for item in parsed.items
            ],
        )

    def import_csv(self, quiz_id: int, content: str, teacher: User) -> ImportReportOut:
        quiz = self._get_editable_quiz(quiz_id, teacher)
        if not content.strip():
            raise BadRequestError("Contenu CSV vide.")
        if len(content.encode("utf-8")) > self.settings.max_import_bytes:
            raise BadRequestError("Fichier CSV trop volumineux.")

        existing = self.questions.get_existing_prompts_lower(quiz.id)
        parsed = parse_csv_questions(
            content,
            fallback_category=quiz.category,
            existing_prompts_lower=existing,
            max_rows=self.settings.max_import_rows,
        )
        return self._persist_and_format(quiz, parsed)

    def import_sample_csv(self, quiz_id: int, teacher: User) -> ImportReportOut:
        quiz = self._get_editable_quiz(quiz_id, teacher)
        existing = self.questions.get_existing_prompts_lower(quiz.id)
        parsed = parse_csv_questions(
            SAMPLE_CSV_WITH_ERRORS,
            fallback_category=quiz.category,
            existing_prompts_lower=existing,
            max_rows=self.settings.max_import_rows,
        )
        return self._persist_and_format(quiz, parsed)

    def import_json(self, quiz_id: int, payload: JsonImportIn, teacher: User) -> ImportReportOut:
        quiz = self._get_editable_quiz(quiz_id, teacher)
        existing = self.questions.get_existing_prompts_lower(quiz.id)

        if payload.content is not None:
            if not payload.content.strip():
                raise BadRequestError("Contenu JSON vide.")
            if len(payload.content.encode("utf-8")) > self.settings.max_import_bytes:
                raise BadRequestError("Fichier JSON trop volumineux.")
            parsed, error_msg = parse_json_questions_text(
                payload.content,
                fallback_category=quiz.category,
                existing_prompts_lower=existing,
                max_rows=self.settings.max_import_rows,
            )
            if parsed is None:
                raise BadRequestError(error_msg or "Contenu JSON invalide.")
        elif payload.items is not None:
            parsed = parse_json_question_items(
                payload.items,
                fallback_category=quiz.category,
                existing_prompts_lower=existing,
                max_rows=self.settings.max_import_rows,
            )
        else:
            raise BadRequestError("Fournissez soit « content » (JSON brut), soit « items ».")

        return self._persist_and_format(quiz, parsed)

    def commit_opentdb(
        self, quiz_id: int, raw_items: list[dict[str, object]], teacher: User
    ) -> ImportReportOut:
        quiz = self._get_editable_quiz(quiz_id, teacher)
        existing = self.questions.get_existing_prompts_lower(quiz.id)
        parsed = parse_json_question_items(
            raw_items,
            fallback_category=quiz.category,
            existing_prompts_lower=existing,
            max_rows=self.settings.max_import_rows,
        )
        return self._persist_and_format(quiz, parsed)
