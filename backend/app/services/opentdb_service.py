import threading
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.schemas.import_schema import OpenTdbPreviewItemOut, OpenTdbPreviewResponseOut
from app.services.import_parser import decode_html_entities

_OPENTDB_ERROR_MESSAGES: dict[int, str] = {
    1: (
        "Open Trivia DB ne possède pas assez de questions pour ce filtre ; "
        "sélection locale proposée."
    ),
    2: "Paramètres refusés par Open Trivia DB ; sélection locale proposée.",
    3: "Jeton de session Open Trivia DB introuvable ; sélection locale proposée.",
    4: "Jeton de session Open Trivia DB épuisé ; sélection locale proposée.",
    5: "Limite de débit Open Trivia DB atteinte ; sélection locale proposée.",
}

CURATED_TRIVIA_FALLBACK: list[OpenTdbPreviewItemOut] = [
    OpenTdbPreviewItemOut(
        temp_id="t-1",
        prompt=(
            "Quel langage est nativement exécuté par les navigateurs modernes "
            "sans compilation préalable ?"
        ),
        difficulty="EASY",
        options=["JavaScript", "Rust", "Kotlin", "Go"],
        correct_index=1,
    ),
    OpenTdbPreviewItemOut(
        temp_id="t-2",
        prompt="Quelle structure de données garantit l’accès au minimum en O(1) ?",
        difficulty="MEDIUM",
        options=[
            "Tas min (Min-Heap)",
            "File FIFO",
            "Liste simplement chaînée",
            "Table de hachage",
        ],
        correct_index=1,
    ),
    OpenTdbPreviewItemOut(
        temp_id="t-3",
        prompt="Dans le modèle OSI, à quelle couche appartient le protocole TCP ?",
        difficulty="EASY",
        options=[
            "Couche 2 — Liaison",
            "Couche 4 — Transport",
            "Couche 6 — Présentation",
            "Couche 7 — Application",
        ],
        correct_index=2,
    ),
    OpenTdbPreviewItemOut(
        temp_id="t-4",
        prompt="Quel est l’avantage principal de TLS 1.3 par rapport à TLS 1.2 ?",
        difficulty="HARD",
        options=[
            "Suppression complète du chiffrement",
            "Poignée de main réduite et retrait d’algorithmes obsolètes",
            "Utilisation obligatoire du port 80",
            "Absence de certificats serveur",
        ],
        correct_index=2,
    ),
    OpenTdbPreviewItemOut(
        temp_id="t-5",
        prompt=(
            "Quelle commande Git permet de créer et basculer vers une nouvelle "
            "branche en une étape ?"
        ),
        difficulty="EASY",
        options=[
            "git branch -d",
            "git switch -c nom-branche",
            "git merge nom-branche",
            "git stash",
        ],
        correct_index=2,
    ),
]


_MAX_CACHE_ENTRIES = 64
_cache_lock = threading.Lock()
_preview_cache: dict[tuple[int, str, int], tuple[float, OpenTdbPreviewResponseOut]] = {}


def clear_opentdb_cache() -> None:
    """Clear cached Open Trivia DB previews (useful for deterministic tests)."""
    with _cache_lock:
        _preview_cache.clear()


class OpenTdbService:
    """Safe Open Trivia DB client (fixed HTTPS host, timeout, TTL cache, no redirects)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _get_cached(self, key: tuple[int, str, int]) -> OpenTdbPreviewResponseOut | None:
        ttl = self.settings.opentdb_cache_ttl_seconds
        if ttl <= 0:
            return None
        now = time.monotonic()
        with _cache_lock:
            entry = _preview_cache.get(key)
            if entry is None:
                return None
            expires_at, cached_response = entry
            if now >= expires_at:
                _preview_cache.pop(key, None)
                return None
            return cached_response

    def _set_cached(self, key: tuple[int, str, int], value: OpenTdbPreviewResponseOut) -> None:
        ttl = self.settings.opentdb_cache_ttl_seconds
        if ttl <= 0:
            return
        expires_at = time.monotonic() + ttl
        with _cache_lock:
            if len(_preview_cache) >= _MAX_CACHE_ENTRIES and key not in _preview_cache:
                oldest_key = min(_preview_cache, key=lambda k: _preview_cache[k][0])
                _preview_cache.pop(oldest_key, None)
            _preview_cache[key] = (expires_at, value)

    def fetch_preview(
        self,
        *,
        category: int,
        difficulty: str,
        amount: int,
    ) -> OpenTdbPreviewResponseOut:
        safe_category = max(9, min(32, int(category)))
        safe_difficulty = difficulty if difficulty in ("easy", "medium", "hard") else "medium"
        safe_amount = max(1, min(12, int(amount)))
        cache_key = (safe_category, safe_difficulty, safe_amount)

        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        params = {
            "amount": str(safe_amount),
            "category": str(safe_category),
            "difficulty": safe_difficulty,
            "type": "multiple",
        }

        try:
            with httpx.Client(
                timeout=self.settings.opentdb_timeout_seconds,
                follow_redirects=False,
            ) as client:
                response = client.get(self.settings.opentdb_base_url, params=params)
                response.raise_for_status()
                payload: Any = response.json()
        except (httpx.HTTPError, ValueError):
            return self._fallback_response()

        if not isinstance(payload, dict):
            return self._fallback_response(
                "Réponse inattendue d’Open Trivia DB ; sélection locale proposée."
            )

        response_code = payload.get("response_code")
        if response_code != 0:
            code_int = response_code if isinstance(response_code, int) else -1
            return self._fallback_response(
                _OPENTDB_ERROR_MESSAGES.get(
                    code_int,
                    "Open Trivia DB a renvoyé un statut invalide ; sélection locale proposée.",
                )
            )

        results = payload.get("results")
        if not isinstance(results, list) or not results:
            return self._fallback_response(
                "Aucune question retournée par Open Trivia DB ; sélection locale proposée."
            )

        timestamp = int(time.time() * 1000)
        items: list[OpenTdbPreviewItemOut] = []
        for idx, row in enumerate(results):
            if not isinstance(row, dict):
                continue
            correct_raw = row.get("correct_answer")
            incorrect_raw = row.get("incorrect_answers")
            question_raw = row.get("question")
            row_diff = str(row.get("difficulty", safe_difficulty)).upper()
            if (
                not isinstance(correct_raw, str)
                or not isinstance(question_raw, str)
                or not isinstance(incorrect_raw, list)
                or len(incorrect_raw) < 3
                or not all(isinstance(opt, str) for opt in incorrect_raw[:3])
                or row_diff not in ("EASY", "MEDIUM", "HARD")
            ):
                continue

            correct = decode_html_entities(correct_raw)
            all_options = [
                correct,
                *(decode_html_entities(opt) for opt in incorrect_raw[:3]),
            ]
            if len({opt.lower() for opt in all_options}) < 4:
                continue

            shift = (idx + 1) % len(all_options)
            rotated = all_options[shift:] + all_options[:shift]
            correct_index = rotated.index(correct) + 1

            items.append(
                OpenTdbPreviewItemOut(
                    temp_id=f"otdb-{idx}-{timestamp}",
                    prompt=decode_html_entities(question_raw),
                    difficulty=row_diff,
                    options=rotated,
                    correct_index=correct_index,
                )
            )

        if not items:
            return self._fallback_response(
                "Les questions reçues d’Open Trivia DB étaient invalides ; "
                "sélection locale proposée."
            )

        result = OpenTdbPreviewResponseOut(source="opentdb", items=items)
        self._set_cached(cache_key, result)
        return result

    def _fallback_response(self, notice: str | None = None) -> OpenTdbPreviewResponseOut:
        return OpenTdbPreviewResponseOut(
            source="curated_fallback",
            notice=notice
            or (
                "Open Trivia DB n’étant pas joignable depuis cet environnement, "
                "une sélection technique locale est proposée."
            ),
            items=CURATED_TRIVIA_FALLBACK,
        )
