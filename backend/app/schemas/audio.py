from pydantic import BaseModel, ConfigDict, Field


class AudioUploadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quiz_id: int = Field(ge=1)
    filename: str = Field(min_length=1, max_length=200)
    mime_type: str = Field(min_length=3, max_length=100)
    # Upper bound accommodates 10 MB binary (~13.4 MB base64)
    data_base64: str = Field(min_length=8, max_length=15_000_000)


class AudioUploadOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audio_url: str
    mime_type: str
    size_bytes: int
