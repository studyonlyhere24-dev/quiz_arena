"""Pure bilingual resolution and validation helpers for single-quiz FR/EN mode.

Zero FastAPI or database imports so all fallback and validation rules are
directly unit-testable.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Literal

LanguageLiteral = Literal["fr", "en"]


def normalize_lang_code(value: Any, default: LanguageLiteral = "fr") -> LanguageLiteral:
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned == "fr":
            return "fr"
        if cleaned == "en":
            return "en"
    if hasattr(value, "value"):
        return normalize_lang_code(value.value, default=default)
    return default


def secondary_language(default_lang: Any) -> LanguageLiteral:
    return "en" if normalize_lang_code(default_lang) == "fr" else "fr"


def resolve_requested_language(
    default_lang: Any,
    allow_bilingual: bool,
    requested_lang: Any = None,
) -> LanguageLiteral:
    """Resolve the active display language strictly respecting bilingual policy."""
    base = normalize_lang_code(default_lang, default="fr")
    if not allow_bilingual:
        return base
    if requested_lang is None or requested_lang == "":
        return base
    return normalize_lang_code(requested_lang, default=base)


def _clean_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _option_text(item: Any) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, Mapping) and isinstance(item.get("text"), str):
        return item["text"].strip()
    return ""


def normalize_bilingual_options(
    raw_options: Sequence[Any] | None,
    *,
    expected_count: int = 4,
) -> tuple[list[dict[str, object]] | None, str | None]:
    """Validate optional secondary-language options keeping exact index order.

    Returns ``(None, None)`` when omitted or empty, ``(options, None)`` when
    valid, or ``(None, error_message)`` when partially or invalidly populated.
    """
    if raw_options is None:
        return None, None
    if len(raw_options) == 0:
        return None, None

    texts = [_option_text(item) for item in raw_options]
    if all(len(t) == 0 for t in texts):
        return None, None

    if len(texts) != expected_count or any(len(t) == 0 for t in texts):
        return (
            None,
            f"La traduction doit renseigner exactement {expected_count} options non vides dans le même ordre que la bonne réponse.",
        )

    if len({t.lower() for t in texts}) < expected_count:
        return None, "Les options traduites contiennent un doublon."

    return [{"index": idx + 1, "text": text} for idx, text in enumerate(texts)], None


def _has_valid_options(raw_options: Any, expected_count: int) -> bool:
    if not isinstance(raw_options, list) or len(raw_options) != expected_count:
        return False
    texts = [_option_text(opt) for opt in raw_options]
    return all(len(t) > 0 for t in texts)


def resolve_localized_text(
    *,
    target_lang: LanguageLiteral,
    default_lang: LanguageLiteral,
    text_fr: str | None,
    text_en: str | None,
    canonical: str | None,
) -> str:
    """Resolve localized string with strict fallback: target -> default -> canonical."""
    values: dict[LanguageLiteral, str] = {
        "fr": _clean_text(text_fr),
        "en": _clean_text(text_en),
    }
    if values[target_lang]:
        return values[target_lang]
    if values[default_lang]:
        return values[default_lang]
    return _clean_text(canonical)


def resolve_localized_optional_text(
    *,
    target_lang: LanguageLiteral,
    default_lang: LanguageLiteral,
    text_fr: str | None,
    text_en: str | None,
    canonical: str | None,
) -> str | None:
    resolved = resolve_localized_text(
        target_lang=target_lang,
        default_lang=default_lang,
        text_fr=text_fr,
        text_en=text_en,
        canonical=canonical,
    )
    return resolved or None


def resolve_localized_options(
    *,
    target_lang: LanguageLiteral,
    default_lang: LanguageLiteral,
    options_fr: list[dict[str, object]] | None,
    options_en: list[dict[str, object]] | None,
    canonical: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Resolve localized options keeping exact count and 1-based index order."""
    expected_count = len(canonical)
    mapping: dict[LanguageLiteral, list[dict[str, object]] | None] = {
        "fr": options_fr,
        "en": options_en,
    }
    chosen = mapping[target_lang]
    if _has_valid_options(chosen, expected_count):
        return [
            {"index": idx + 1, "text": _option_text(opt)} for idx, opt in enumerate(chosen or [])
        ]
    fallback = mapping[default_lang]
    if _has_valid_options(fallback, expected_count):
        return [
            {"index": idx + 1, "text": _option_text(opt)} for idx, opt in enumerate(fallback or [])
        ]
    return [{"index": idx + 1, "text": _option_text(opt)} for idx, opt in enumerate(canonical)]


def is_question_translated(
    *,
    target_lang: LanguageLiteral,
    default_lang: LanguageLiteral,
    prompt_fr: str | None,
    prompt_en: str | None,
    options_fr: list[dict[str, object]] | None,
    options_en: list[dict[str, object]] | None,
    canonical_options: list[dict[str, object]],
) -> bool:
    """Return True when a question has a complete translation for ``target_lang``."""
    expected_count = len(canonical_options)
    if target_lang == default_lang:
        return True
    if target_lang == "en":
        return bool(_clean_text(prompt_en)) and _has_valid_options(options_en, expected_count)
    return bool(_clean_text(prompt_fr)) and _has_valid_options(options_fr, expected_count)


def build_quiz_publish_warnings(
    *,
    default_lang: LanguageLiteral,
    allow_bilingual: bool,
    title_fr: str | None,
    title_en: str | None,
    untranslated_question_count: int,
) -> list[str]:
    """Return non-blocking warnings when publishing a bilingual quiz with gaps."""
    if not allow_bilingual:
        return []
    sec = secondary_language(default_lang)
    sec_label = "anglais (EN)" if sec == "en" else "français (FR)"
    default_label = "français (FR)" if default_lang == "fr" else "anglais (EN)"
    warnings: list[str] = []

    sec_title = title_en if sec == "en" else title_fr
    if not _clean_text(sec_title):
        warnings.append(
            f"Le titre en {sec_label} n’est pas encore renseigné : repli automatique vers le titre en {default_label}."
        )
    if untranslated_question_count > 0:
        warnings.append(
            f"{untranslated_question_count} question(s) n’ont pas encore de traduction complète en {sec_label} : repli automatique vers le {default_label}."
        )
    return warnings
