"""Chat transport schemas."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10_000)
    session_id: str = Field(..., description="Client-generated UUID")
    images: list[str] | None = Field(default=None, max_length=8)
