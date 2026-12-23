from pydantic import BaseModel, ConfigDict, Field

from app.llm.base import Outcome
from app.schemas.agent import SafeText


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: SafeText = Field(pattern=r"\S", max_length=10_000)


class ReplyResponse(BaseModel):
    text: str
    outcome: Outcome
    model: str
    agent_version: int
    input_tokens: int
    output_tokens: int
