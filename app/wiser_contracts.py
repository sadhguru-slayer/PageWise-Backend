"""Canonical Pydantic contracts for Wiser AI cooperative analysis.

Guarantees identical structured output regardless of which underlying AI engine
executes the request.
"""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


DiagnosisMode = Literal["optimal", "targeted_polish", "restructure_recommended"]
ActionType = Literal[
    "bullet_polish",
    "bullet_consolidate",
    "entry_reorder",
    "entry_move",
    "section_modernize",
    "section_remove_flagged",
    "typo_cleanup",
    "clarification_request",
    "header_modernize",
]
RiskLevel = Literal["low", "medium", "high"]
OutlierSeverity = Literal["info", "warning", "critical"]


class OutlierFlag(BaseModel):
    code: str
    severity: OutlierSeverity = "warning"
    section_id: Optional[str] = None
    section_title: Optional[str] = None
    item_ids: List[str] = Field(default_factory=list)
    message: str
    evidence: List[str] = Field(default_factory=list)


class WiserDiagnosis(BaseModel):
    mode: DiagnosisMode = "targeted_polish"
    summary: str = ""
    strengths: List[str] = Field(default_factory=list)
    outlier_summary: List[str] = Field(default_factory=list)
    no_change_reason: Optional[str] = None
    strong_section_ids: List[str] = Field(default_factory=list)


class ActionProposal(BaseModel):
    id: str
    action_type: ActionType
    title: str = ""
    risk_level: RiskLevel = "low"
    auto_apply_safe: bool = False
    user_confirmation_required: bool = False
    needs_review: bool = False
    review_reason: Optional[str] = None

    section_id: Optional[str] = None
    section_title: Optional[str] = None
    target_section_id: Optional[str] = None
    target_section_title: Optional[str] = None
    target_section_type: Optional[str] = None

    source_item_ids: List[str] = Field(default_factory=list)
    source_point_indices: List[int] = Field(default_factory=list)

    # Preview payloads
    before_preview: List[str] = Field(default_factory=list)
    after_preview: List[str] = Field(default_factory=list)

    # Structured payloads for specialized actions
    ordered_item_ids: List[str] = Field(default_factory=list)
    header_patch: Optional[Dict[str, Any]] = None
    replacements: List[Dict[str, str]] = Field(default_factory=list)

    # Verification & lossless tracking
    retained_facts: List[str] = Field(default_factory=list)
    dropped_facts: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)

    rationale: str = ""
    relevance_to_role: str = ""
    evidence_source: str = "current_resume"
    verification_status: str = "supported"
    change_type: str = "wording"


class WiserAnalysisMeta(BaseModel):
    fingerprint: str = ""
    cache_hit: bool = False
    template_key: Optional[str] = None
    schema_sections_count: int = 0
    outliers_detected: int = 0
    proposals_before_filter: int = 0
    proposals_suppressed: int = 0
