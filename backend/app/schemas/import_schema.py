from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.question import Difficulty


class ImportReportItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_number: int
    status: Literal["FIT", "BOUNCE_OUT"]
    preview: str
    reason: str | None = None


class ImportReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    accepted: int
    rejected: int
    items: list[ImportReportItemOut]


class CsvImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=600_000)


class JsonImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, max_length=600_000)
    items: list[dict[str, Any]] | None = Field(default=None, max_length=500)


class OpenTdbPreviewItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    temp_id: str
    prompt: str
    difficulty: Difficulty
    options: list[str]
    correct_index: int = Field(ge=1, le=4)


class OpenTdbPreviewResponseOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["opentdb", "curated_fallback"]
    notice: str | None = None
    items: list[OpenTdbPreviewItemOut]


class OpenTdbCommitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[dict[str, Any]] = Field(min_length=1, max_length=500)
