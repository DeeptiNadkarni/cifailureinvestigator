from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_url: str = Field(min_length=1, max_length=300)
    action: Literal["investigate", "follow_up", "compare_success", "draft_fix", "check_later"] = "investigate"
    question: str = Field(default="", max_length=600)
    comparison_run_url: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def action_arguments(self):
        self.question = self.question.strip()
        if self.action == "follow_up" and not self.question:
            raise ValueError("A follow-up question is required")
        if self.action == "check_later" and not self.comparison_run_url:
            raise ValueError("A later run URL is required")
        if self.comparison_run_url and self.action not in {"compare_success", "check_later"}:
            raise ValueError("Only comparison actions accept a second run")
        if self.question and self.action not in {"follow_up", "draft_fix"}:
            raise ValueError("Only follow-up and fix actions accept a question")
        return self


class Evidence(BaseModel):
    id: str
    kind: Literal["log", "file", "web", "metadata"]
    title: str
    content: str
    url: str | None = None
    retrieved_at: str | None = None
    published_date: str | None = None
    retrieval_method: str | None = None


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=180)
    explanation: str = Field(max_length=2000)
    evidence_ids: list[str] = Field(min_length=1, max_length=8)
    recommendation: str = Field(max_length=1500)


class PatchEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=200)
    before: str = Field(min_length=1, max_length=1500)
    after: str = Field(max_length=2000)
    evidence_ids: list[str] = Field(min_length=1, max_length=8)


class FixDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edits: list[PatchEdit] = Field(min_length=1, max_length=3)
    caveats: list[Annotated[str, StringConstraints(max_length=500)]] = Field(min_length=1, max_length=3)


class Diagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["diagnosed", "partial", "insufficient_evidence"]
    summary: str = Field(max_length=2000)
    findings: list[Finding] = Field(max_length=5)
    unknowns: list[Annotated[str, StringConstraints(max_length=500)]] = Field(default_factory=list, max_length=5)
    fix_draft: FixDraft | None = None


class InvestigationError(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)
