import base64
import binascii
import hashlib
import logging
import re
import time
from dataclasses import dataclass
from typing import Final

import httpx

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ServiceUnavailableError

logger = logging.getLogger(__name__)

ALLOWED_AUDIO_MIME_TO_EXT: Final[dict[str, str]] = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/m4a": "m4a",
    "audio/webm": "webm",
}

ALLOWED_AUDIO_EXTENSIONS: Final[set[str]] = {"mp3", "wav", "ogg", "m4a", "webm"}

_CLOUDINARY_AUDIO_URL_RE: Final[re.Pattern[str]] = re.compile(
    r"^https://res\.cloudinary\.com/[a-z0-9_-]+/(video|raw|auto)/upload/"
    r"(?:v\d+/)?([a-zA-Z0-9_./-]+)\.(mp3|wav|ogg|m4a|webm)$",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class CloudinaryUploadResult:
    audio_url: str
    public_id: str
    mime_type: str
    size_bytes: int


def normalize_audio_mime(mime_type: str) -> str:
    return mime_type.split(";", 1)[0].strip().lower()


def validate_cloudinary_audio_url(url: str | None) -> tuple[str | None, str | None]:
    """Validate an HTTPS Cloudinary audio URL and extract its public_id when valid."""
    if url is None or not url.strip():
        return (None, None)
    cleaned = url.strip()
    if "?" in cleaned or "#" in cleaned or ".." in cleaned:
        raise BadRequestError("URL audio Cloudinary invalide.")
    match = _CLOUDINARY_AUDIO_URL_RE.match(cleaned)
    if not match:
        raise BadRequestError(
            "URL audio refusée : seule une URL HTTPS valide https://res.cloudinary.com/... est autorisée."
        )
    return (cleaned, match.group(2))


def matches_audio_magic_bytes(data: bytes, ext: str) -> bool:
    """Inspect binary file signature to prevent disguised non-audio uploads."""
    if len(data) < 4:
        return False
    normalized = ext.lower()
    if normalized == "wav":
        return len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WAVE"
    if normalized == "ogg":
        return data[0:4] == b"OggS"
    if normalized == "mp3":
        is_id3 = data[0:3] == b"ID3"
        is_frame_sync = data[0] == 0xFF and (data[1] & 0xE0) == 0xE0
        return is_id3 or is_frame_sync
    if normalized == "m4a":
        return len(data) >= 8 and data[4:8] == b"ftyp"
    if normalized == "webm":
        return data[0:4] == b"\x1a\x45\xdf\xa3"
    return False


def build_cloudinary_signature(params: dict[str, str], api_secret: str) -> str:
    """Generate the SHA-1 signature required by Cloudinary signed REST endpoints."""
    sorted_pairs = "&".join(
        f"{key}={value}" for key, value in sorted(params.items()) if value != ""
    )
    payload = f"{sorted_pairs}{api_secret}".encode()
    return hashlib.sha1(payload).hexdigest()


def decode_and_validate_audio(
    *,
    filename: str,
    mime_type: str,
    data_base64: str,
    max_bytes: int,
) -> tuple[bytes, str, str]:
    """Decode base64 audio payload and enforce MIME, extension, size, and magic-byte rules."""
    base_mime = normalize_audio_mime(mime_type)
    ext = ALLOWED_AUDIO_MIME_TO_EXT.get(base_mime)
    if ext is None:
        raise BadRequestError(
            "Format audio non pris en charge (autorisés : MP3, WAV, OGG, M4A, WebM)."
        )

    lower_name = filename.strip().lower()
    if "." in lower_name:
        file_ext = lower_name.rsplit(".", 1)[-1]
        if file_ext not in ALLOWED_AUDIO_EXTENSIONS:
            raise BadRequestError(
                "Extension audio refusée (autorisées : .mp3, .wav, .ogg, .m4a, .webm)."
            )

    try:
        raw = base64.b64decode(data_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BadRequestError("Contenu audio base64 invalide.") from exc

    if not raw:
        raise BadRequestError("Fichier audio vide.")
    if len(raw) > max_bytes:
        raise BadRequestError(
            f"Fichier audio trop volumineux ({max_bytes // (1024 * 1024)} Mo maximum)."
        )
    if not matches_audio_magic_bytes(raw, ext):
        raise BadRequestError(
            "La signature binaire du fichier ne correspond pas à un fichier audio valide."
        )

    return (raw, base_mime, ext)


class CloudinaryService:
    """Stateless Cloudinary REST client for signed audio upload and deletion via httpx."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _require_credentials(self) -> tuple[str, str, str]:
        creds = self.settings.cloudinary_credentials
        if creds is None:
            raise ServiceUnavailableError(
                "Le stockage audio Cloudinary n’est pas configuré sur le serveur. "
                "Définissez CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY et "
                "CLOUDINARY_API_SECRET dans backend/.env."
            )
        return creds

    def upload_audio(
        self,
        *,
        filename: str,
        mime_type: str,
        data_base64: str,
        quiz_id: int,
    ) -> CloudinaryUploadResult:
        """Validate and upload an audio file directly from memory to Cloudinary."""
        cloud_name, api_key, api_secret = self._require_credentials()
        raw, base_mime, ext = decode_and_validate_audio(
            filename=filename,
            mime_type=mime_type,
            data_base64=data_base64,
            max_bytes=self.settings.audio_max_bytes,
        )

        timestamp = str(int(time.time()))
        folder = f"{self.settings.cloudinary_audio_folder.strip('/')}/quiz_{quiz_id}"
        signed_params = {"folder": folder, "timestamp": timestamp}
        signature = build_cloudinary_signature(signed_params, api_secret)

        upload_url = f"https://api.cloudinary.com/v1_1/{cloud_name}/video/upload"
        files = {"file": (f"audio.{ext}", raw, base_mime)}
        data = {
            "api_key": api_key,
            "timestamp": timestamp,
            "folder": folder,
            "signature": signature,
        }

        try:
            with httpx.Client(timeout=self.settings.cloudinary_timeout_seconds) as client:
                response = client.post(upload_url, data=data, files=files)
        except httpx.HTTPError as exc:
            logger.warning("Cloudinary upload network error: %s", exc)
            raise ServiceUnavailableError(
                "Service audio Cloudinary momentanément inaccessible. Réessayez plus tard."
            ) from exc

        if response.status_code >= 400:
            logger.warning(
                "Cloudinary upload rejected (%s): %s",
                response.status_code,
                response.text[:300],
            )
            raise BadRequestError("Échec de l’envoi de l’extrait audio vers Cloudinary.")

        body = response.json()
        secure_url = str(body.get("secure_url") or "")
        public_id = str(body.get("public_id") or "")
        if not secure_url.startswith("https://res.cloudinary.com/") or not public_id:
            raise BadRequestError("Réponse Cloudinary invalide.")

        return CloudinaryUploadResult(
            audio_url=secure_url,
            public_id=public_id,
            mime_type=base_mime,
            size_bytes=len(raw),
        )

    def delete_audio(self, public_id: str | None) -> bool:
        """Delete an audio asset from Cloudinary without blocking DB deletion on network errors."""
        if not public_id or not public_id.strip():
            return False
        creds = self.settings.cloudinary_credentials
        if creds is None:
            logger.info("Skipping Cloudinary delete for %s (unconfigured).", public_id)
            return False

        cloud_name, api_key, api_secret = creds
        timestamp = str(int(time.time()))
        signed_params = {
            "invalidate": "true",
            "public_id": public_id.strip(),
            "timestamp": timestamp,
        }
        signature = build_cloudinary_signature(signed_params, api_secret)
        destroy_url = f"https://api.cloudinary.com/v1_1/{cloud_name}/video/destroy"
        payload = {
            "api_key": api_key,
            "timestamp": timestamp,
            "public_id": public_id.strip(),
            "invalidate": "true",
            "signature": signature,
        }

        try:
            with httpx.Client(timeout=self.settings.cloudinary_timeout_seconds) as client:
                response = client.post(destroy_url, data=payload)
            if response.status_code >= 400:
                logger.warning(
                    "Cloudinary destroy failed (%s) for %s: %s",
                    response.status_code,
                    public_id,
                    response.text[:200],
                )
                return False
            return True
        except httpx.HTTPError as exc:
            logger.warning("Cloudinary destroy network error for %s: %s", public_id, exc)
            return False
