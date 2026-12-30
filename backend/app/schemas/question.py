from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.question import Difficulty


class QuestionOptionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=1, le=4)
    text: str


class QuestionCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=5, max_length=2000)
    prompt_fr: str | None = Field(default=None, max_length=2000)
    prompt_en: str | None = Field(default=None, max_length=2000)
    code_snippet: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    difficulty: Difficulty
    options: list[str | dict[str, Any]] = Field(min_length=4, max_length=4)
    options_fr: list[str | dict[str, Any]] | None = None
    options_en: list[str | dict[str, Any]] | None = None
    correct_index: int = Field(ge=1, le=4)
    explanation: str | None = Field(default=None, max_length=2000)
    explanation_fr: str | None = Field(default=None, max_length=2000)
    explanation_en: str | None = Field(default=None, max_length=2000)
    audio_url: str | None = Field(default=None, max_length=1000)
    audio_label: str | None = Field(default=None, max_length=160)
    audio_max_plays: int | None = Field(default=None, ge=1, le=10)

    @field_validator(
        "prompt",
        "prompt_fr",
        "prompt_en",
        "code_snippet",
        "category",
        "explanation",
        "explanation_fr",
        "explanation_en",
        "audio_url",
        "audio_label",
        mode="before",
    )
    @classmethod
    def strip_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class QuestionUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str | None = Field(default=None, min_length=5, max_length=2000)
    prompt_fr: str | None = Field(default=None, max_length=2000)
    prompt_en: str | None = Field(default=None, max_length=2000)
    code_snippet: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    difficulty: Difficulty | None = None
    options: list[str | dict[str, Any]] | None = Field(default=None, min_length=4, max_length=4)
    options_fr: list[str | dict[str, Any]] | None = None
    options_en: list[str | dict[str, Any]] | None = None
    correct_index: int | None = Field(default=None, ge=1, le=4)
    explanation: str | None = Field(default=None, max_length=2000)
    explanation_fr: str | None = Field(default=None, max_length=2000)
    explanation_en: str | None = Field(default=None, max_length=2000)
    audio_url: str | None = Field(default=None, max_length=1000)
    audio_label: str | None = Field(default=None, max_length=160)
    audio_max_plays: int | None = Field(default=None, ge=1, le=10)

    @field_validator(
        "prompt",
        "prompt_fr",
        "prompt_en",
        "code_snippet",
        "category",
        "explanation",
        "explanation_fr",
        "explanation_en",
        "audio_url",
        "audio_label",
        mode="before",
    )
    @classmethod
    def strip_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class TeacherQuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: int
    quiz_id: int
    prompt: str
    prompt_fr: str | None = None
    prompt_en: str | None = None
    code_snippet: str | None = None
    category: str
    difficulty: Difficulty
    options: list[QuestionOptionOut]
    options_fr: list[QuestionOptionOut] | None = None
    options_en: list[QuestionOptionOut] | None = None
    correct_index: int
    explanation: str | None = None
    explanation_fr: str | None = None
    explanation_en: str | None = None
    audio_url: str | None = None
    audio_label: str | None = None
    audio_max_plays: int | None = None
    is_translation_complete: bool = True
