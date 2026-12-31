"""Pure in-memory CSV/JSON question parser with strict validation and reporting.

Zero FastAPI or database imports so all parsing/sanitization rules are unit-testable.
"""

import csv
import html
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from app.services.bilingual import normalize_bilingual_options
from app.services.scoring import DifficultyLiteral

VALID_DIFFICULTIES: dict[str, DifficultyLiteral] = {
    "EASY": "EASY",
    "FACILE": "EASY",
    "MEDIUM": "MEDIUM",
    "MOYEN": "MEDIUM",
    "MOYENNE": "MEDIUM",
    "HARD": "HARD",
    "DIFFICILE": "HARD",
}

_FORMULA_PREFIX_RE = re.compile(r"^[=+\-@\t\r]")

SAMPLE_CSV_WITH_ERRORS = "\n".join(
    [
        "prompt,difficulty,opt1,opt2,opt3,opt4,correct_index,category,explanation",
        "Quel protocole attribue automatiquement une adresse IP sur un réseau local ?,EASY,DNS,DHCP,SMTP,SSH,2,Réseaux,DHCP gère l’allocation dynamique des adresses.",
        "Quelle structure est utilisée pour implémenter un cache LRU efficace ?,HARD,Tableau trié,Liste doublement chaînée et table de hachage,Pile simple,Arbre binaire non équilibré,2,Algorithmique,Cette combinaison assure accès et éviction en O(1).",
        "Oh?,EASY,A,B,C,D,1,Test,Énoncé volontairement trop court.",
        "Quel mot-clé SQL évite les doublons dans un résultat SELECT ?,MEDIUM,UNIQUE,DISTINCT,SINGLE,FILTER,2,Bases de données,DISTINCT déduplique les lignes retournées.",
        "Question avec indice invalide ?,EASY,Un,Deux,Trois,Quatre,9,Test,Indice hors plage 1..4.",
        "Question avec options dupliquées ?,MEDIUM,Pareil,Pareil,Trois,Quatre,1,Test,Doublon détecté.",
        "Quel algorithme recherche un plus court chemin sans poids négatifs ?,MEDIUM,Dijkstra,QuickSort,BubbleSort,DFS,1,Algorithmique,Dijkstra exploite une file de priorité.",
    ]
)


@dataclass(frozen=True)
class ParsedQuestionCandidate:
    prompt: str
    category: str
    difficulty: DifficultyLiteral
    options: tuple[str, str, str, str]
    correct_index: int
    explanation: str | None = None
    prompt_fr: str | None = None
    prompt_en: str | None = None
    options_fr: tuple[str, str, str, str] | None = None
    options_en: tuple[str, str, str, str] | None = None
    explanation_fr: str | None = None
    explanation_en: str | None = None


@dataclass(frozen=True)
class ImportReportItem:
    line_number: int
    status: Literal["FIT", "BOUNCE_OUT"]
    preview: str
    reason: str | None = None


@dataclass(frozen=True)
class ParsedImportResult:
    accepted_questions: list[ParsedQuestionCandidate]
    items: list[ImportReportItem]
    total: int
    accepted: int
    rejected: int


def sanitize_csv_text_cell(value: str) -> str:
    """Neutralize spreadsheet formula injection characters in text cells."""
    trimmed = value.strip()
    if _FORMULA_PREFIX_RE.match(trimmed):
        return f"'{trimmed}"
    return trimmed


def decode_html_entities(text: str) -> str:
    """Decode HTML character entities safely without interpreting tags."""
    return html.unescape(text)


def _preview_text(raw: Any, fallback: str) -> str:
    source = raw.strip() if isinstance(raw, str) and raw.strip() else fallback
    if len(source) > 72:
        return f"{source[:69]}..."
    return source


def _detect_delimiter(sample_line: str) -> str:
    """Pick semicolon when present outside quotes more often than comma."""
    in_quotes = False
    commas = 0
    semicolons = 0
    for ch in sample_line:
        if ch == '"':
            in_quotes = not in_quotes
        elif not in_quotes:
            if ch == ",":
                commas += 1
            elif ch == ";":
                semicolons += 1
    return ";" if semicolons > commas else ","


def validate_question_candidate(
    raw: dict[str, Any],
    fallback_category: str = "Général",
) -> tuple[ParsedQuestionCandidate | None, str | None]:
    """Validate and normalize a single question dictionary.

    Returns ``(candidate, None)`` when valid or ``(None, reason)`` when rejected.
    """
    prompt_raw = raw.get("prompt")
    prompt = prompt_raw.strip() if isinstance(prompt_raw, str) else ""
    if len(prompt) < 5:
        return None, "Énoncé trop court ou manquant."

    diff_raw = raw.get("difficulty")
    diff_key = diff_raw.strip().upper() if isinstance(diff_raw, str) else ""
    difficulty = VALID_DIFFICULTIES.get(diff_key)
    if difficulty is None:
        return None, "Difficulté invalide (attendu : EASY, MEDIUM ou HARD)."

    raw_opts = raw.get("options")
    if not isinstance(raw_opts, list):
        return None, "Les 4 options doivent être renseignées."

    opts: list[str] = []
    for item in raw_opts:
        if isinstance(item, str):
            opts.append(item.strip())
        elif isinstance(item, dict) and isinstance(item.get("text"), str):
            opts.append(item["text"].strip())
        else:
            opts.append("")

    if len(opts) != 4 or any(len(opt) == 0 for opt in opts):
        return None, "Les 4 options doivent être renseignées."

    if len({opt.lower() for opt in opts}) < 4:
        return None, "Les options contiennent un doublon."

    correct_raw = raw.get("correct_index")
    if isinstance(correct_raw, bool):
        return None, "Indice de bonne réponse invalide (attendu : 1 à 4)."
    try:
        correct_idx = int(str(correct_raw).strip())
        if isinstance(correct_raw, float) and not correct_raw.is_integer():
            raise ValueError("Non-integer float")
    except (ValueError, TypeError):
        return None, "Indice de bonne réponse invalide (attendu : 1 à 4)."

    if correct_idx < 1 or correct_idx > 4:
        return None, "Indice de bonne réponse invalide (attendu : 1 à 4)."

    cat_raw = raw.get("category")
    category = (
        cat_raw.strip()[:100]
        if isinstance(cat_raw, str) and cat_raw.strip()
        else fallback_category[:100]
    )

    exp_raw = raw.get("explanation")
    explanation = exp_raw.strip() if isinstance(exp_raw, str) and exp_raw.strip() else None

    def _opt_text(key: str) -> str | None:
        val = raw.get(key)
        return val.strip() if isinstance(val, str) and val.strip() else None

    prompt_fr = _opt_text("prompt_fr")
    prompt_en = _opt_text("prompt_en")
    explanation_fr = _opt_text("explanation_fr")
    explanation_en = _opt_text("explanation_en")

    options_fr_norm, err_fr = normalize_bilingual_options(raw.get("options_fr"))
    if err_fr is not None:
        return None, f"Options FR : {err_fr}"
    options_en_norm, err_en = normalize_bilingual_options(raw.get("options_en"))
    if err_en is not None:
        return None, f"Options EN : {err_en}"

    options_fr_tuple = (
        tuple(str(item["text"]) for item in options_fr_norm) if options_fr_norm else None
    )
    options_en_tuple = (
        tuple(str(item["text"]) for item in options_en_norm) if options_en_norm else None
    )

    return (
        ParsedQuestionCandidate(
            prompt=prompt,
            category=category,
            difficulty=difficulty,
            options=(opts[0], opts[1], opts[2], opts[3]),
            correct_index=correct_idx,
            explanation=explanation,
            prompt_fr=prompt_fr,
            prompt_en=prompt_en,
            options_fr=options_fr_tuple,  # type: ignore[arg-type]
            options_en=options_en_tuple,  # type: ignore[arg-type]
            explanation_fr=explanation_fr,
            explanation_en=explanation_en,
        ),
        None,
    )


def parse_csv_questions(
    csv_text: str,
    fallback_category: str = "Général",
    *,
    existing_prompts_lower: set[str] | None = None,
    max_rows: int = 500,
) -> ParsedImportResult:
    """Parse dirty CSV content into validated candidates and a line-by-line report."""
    cleaned_lines = [
        line.strip()
        for line in csv_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if line.strip()
    ]
    if not cleaned_lines:
        return ParsedImportResult(
            accepted_questions=[],
            items=[],
            total=0,
            accepted=0,
            rejected=0,
        )

    delimiter = _detect_delimiter(cleaned_lines[0])
    reader = csv.reader(io.StringIO("\n".join(cleaned_lines)), delimiter=delimiter)
    rows = [[cell.strip() for cell in row] for row in reader]
    if not rows:
        return ParsedImportResult(
            accepted_questions=[],
            items=[],
            total=0,
            accepted=0,
            rejected=0,
        )

    first_cells_list = [cell.lower() for cell in rows[0]]
    first_cells = set(first_cells_list)
    bilingual_headers = {
        "prompt_fr",
        "prompt_en",
        "opt1_fr",
        "opt2_fr",
        "opt3_fr",
        "opt4_fr",
        "opt1_en",
        "opt2_en",
        "opt3_en",
        "opt4_en",
        "explanation_fr",
        "explanation_en",
    }
    has_header = bool(
        first_cells & ({"prompt", "question", "enonce", "énoncé"} | bilingual_headers)
    )
    header_map = {name: idx for idx, name in enumerate(first_cells_list)} if has_header else {}
    use_named_columns = has_header and bool(first_cells & bilingual_headers)
    start_index = 1 if has_header else 0

    def _cell(cols_row: list[str], *keys: str) -> str | None:
        for key in keys:
            idx = header_map.get(key)
            if idx is not None and idx < len(cols_row):
                return cols_row[idx]
        return None

    accepted_questions: list[ParsedQuestionCandidate] = []
    report_items: list[ImportReportItem] = []
    seen_prompts = set(existing_prompts_lower or set())

    for row_idx in range(start_index, len(rows)):
        if len(report_items) >= max_rows:
            report_items.append(
                ImportReportItem(
                    line_number=row_idx + 1,
                    status="BOUNCE_OUT",
                    preview="Limite atteinte",
                    reason=f"Nombre maximal de lignes autorisées dépassé ({max_rows}).",
                )
            )
            break

        line_number = row_idx + 1
        cols = rows[row_idx]
        preview_source = (
            _cell(cols, "prompt", "question", "enonce", "énoncé", "prompt_fr", "prompt_en")
            if use_named_columns
            else (cols[0] if cols else "")
        )
        preview = _preview_text(preview_source or "", f"Ligne #{line_number}")

        if use_named_columns:
            prompt_val = _cell(cols, "prompt", "question", "enonce", "énoncé")
            prompt_fr_val = _cell(cols, "prompt_fr")
            prompt_en_val = _cell(cols, "prompt_en")
            opt_base = [_cell(cols, f"opt{i}") or "" for i in range(1, 5)]
            opt_fr = [_cell(cols, f"opt{i}_fr") or "" for i in range(1, 5)]
            opt_en = [_cell(cols, f"opt{i}_en") or "" for i in range(1, 5)]
            if not (prompt_val and prompt_val.strip()):
                prompt_val = prompt_fr_val or prompt_en_val or ""
            if all(not o.strip() for o in opt_base):
                if any(o.strip() for o in opt_fr):
                    opt_base = opt_fr
                elif any(o.strip() for o in opt_en):
                    opt_base = opt_en
            raw_candidate: dict[str, Any] = {
                "prompt": prompt_val,
                "prompt_fr": prompt_fr_val,
                "prompt_en": prompt_en_val,
                "difficulty": _cell(cols, "difficulty", "difficulte", "difficulté") or "",
                "options": opt_base,
                "options_fr": opt_fr if any(o.strip() for o in opt_fr) else None,
                "options_en": opt_en if any(o.strip() for o in opt_en) else None,
                "correct_index": _cell(cols, "correct_index", "correct", "bonne_reponse") or "",
                "category": _cell(cols, "category", "categorie", "catégorie"),
                "explanation": _cell(cols, "explanation", "explication"),
                "explanation_fr": _cell(cols, "explanation_fr"),
                "explanation_en": _cell(cols, "explanation_en"),
            }
        else:
            if len(cols) < 7:
                report_items.append(
                    ImportReportItem(
                        line_number=line_number,
                        status="BOUNCE_OUT",
                        preview=preview,
                        reason="Nombre de colonnes insuffisant (7 attendues minimum).",
                    )
                )
                continue

            raw_candidate = {
                "prompt": cols[0],
                "difficulty": cols[1],
                "options": [cols[2], cols[3], cols[4], cols[5]],
                "correct_index": cols[6],
                "category": cols[7] if len(cols) > 7 else None,
                "explanation": cols[8] if len(cols) > 8 else None,
            }
        candidate, reason = validate_question_candidate(raw_candidate, fallback_category)
        if candidate is None:
            report_items.append(
                ImportReportItem(
                    line_number=line_number,
                    status="BOUNCE_OUT",
                    preview=preview,
                    reason=reason,
                )
            )
            continue

        prompt_key = candidate.prompt.lower()
        if prompt_key in seen_prompts:
            report_items.append(
                ImportReportItem(
                    line_number=line_number,
                    status="BOUNCE_OUT",
                    preview=preview,
                    reason="Doublon détecté dans le fichier importé ou la banque existante.",
                )
            )
            continue

        seen_prompts.add(prompt_key)
        accepted_questions.append(candidate)
        report_items.append(
            ImportReportItem(line_number=line_number, status="FIT", preview=preview)
        )

    return ParsedImportResult(
        accepted_questions=accepted_questions,
        items=report_items,
        total=len(report_items),
        accepted=len(accepted_questions),
        rejected=len(report_items) - len(accepted_questions),
    )


def parse_json_question_items(
    raw_items: Sequence[Any],
    fallback_category: str = "Général",
    *,
    existing_prompts_lower: set[str] | None = None,
    max_rows: int = 500,
) -> ParsedImportResult:
    """Validate a list of dirty JSON question objects into candidates + rejection report."""
    accepted_questions: list[ParsedQuestionCandidate] = []
    report_items: list[ImportReportItem] = []
    seen_prompts = set(existing_prompts_lower or set())

    for idx, entry in enumerate(raw_items):
        if idx >= max_rows:
            report_items.append(
                ImportReportItem(
                    line_number=idx + 1,
                    status="BOUNCE_OUT",
                    preview="Limite atteinte",
                    reason=f"Nombre maximal d’éléments autorisés dépassé ({max_rows}).",
                )
            )
            break

        line_number = idx + 1
        if not isinstance(entry, dict):
            report_items.append(
                ImportReportItem(
                    line_number=line_number,
                    status="BOUNCE_OUT",
                    preview=f"Élément #{line_number}",
                    reason="Chaque entrée JSON doit être un objet.",
                )
            )
            continue

        preview = _preview_text(entry.get("prompt"), f"Élément #{line_number}")
        candidate, reason = validate_question_candidate(entry, fallback_category)
        if candidate is None:
            report_items.append(
                ImportReportItem(
                    line_number=line_number,
                    status="BOUNCE_OUT",
                    preview=preview,
                    reason=reason,
                )
            )
            continue

        prompt_key = candidate.prompt.lower()
        if prompt_key in seen_prompts:
            report_items.append(
                ImportReportItem(
                    line_number=line_number,
                    status="BOUNCE_OUT",
                    preview=preview,
                    reason="Doublon détecté dans le lot importé ou la banque existante.",
                )
            )
            continue

        seen_prompts.add(prompt_key)
        accepted_questions.append(candidate)
        report_items.append(
            ImportReportItem(line_number=line_number, status="FIT", preview=preview)
        )

    return ParsedImportResult(
        accepted_questions=accepted_questions,
        items=report_items,
        total=len(report_items),
        accepted=len(accepted_questions),
        rejected=len(report_items) - len(accepted_questions),
    )


def parse_json_questions_text(
    json_text: str,
    fallback_category: str = "Général",
    *,
    existing_prompts_lower: set[str] | None = None,
    max_rows: int = 500,
) -> tuple[ParsedImportResult | None, str | None]:
    """Decode raw JSON text (array or ``{\"items\": [...]}``) and validate all entries."""
    try:
        decoded = json.loads(json_text)
    except json.JSONDecodeError as exc:
        return None, f"JSON invalide (ligne {exc.lineno}, colonne {exc.colno})."

    if isinstance(decoded, list):
        items = decoded
    elif isinstance(decoded, dict) and isinstance(decoded.get("items"), list):
        items = decoded["items"]
    else:
        return None, "Le JSON doit être un tableau d’objets ou un objet contenant la clé « items »."

    return (
        parse_json_question_items(
            items,
            fallback_category,
            existing_prompts_lower=existing_prompts_lower,
            max_rows=max_rows,
        ),
        None,
    )
