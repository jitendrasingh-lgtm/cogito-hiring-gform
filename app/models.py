from pydantic import BaseModel, Field, field_validator
from typing import Optional


VALID_STATUSES = frozenset({
    "New", "Shortlisted", "On Hold",
    "Background Check", "Hired", "Rejected", "Auto-Rejected",
})


class CandidateSubmission(BaseModel):
    opening_id: str

    # Personal
    name: str
    phone: str
    email: Optional[str] = ""
    dob: Optional[str] = ""
    gender: Optional[str] = ""

    # Location
    current_city: str
    current_state: str
    locality: Optional[str] = ""
    family_in_ncr: Optional[bool] = False
    family_city: Optional[str] = ""

    # Education
    education_level: str  # 10th | 12th | graduate
    has_diploma_or_certification: Optional[bool] = False
    diploma_details: Optional[str] = ""

    # Skills
    computer_skill_level: str  # none | basic | confident
    excel_skill_level: Optional[str] = "none"  # none | basic | proficient

    # Degree
    has_ongoing_degree: Optional[bool] = False
    degree_exam_mode: Optional[str] = "online"  # online | offline

    # Availability
    notice_period_days: Optional[int] = 0
    comfortable_rotating_sundays: Optional[bool] = False
    comfortable_night_shift: Optional[bool] = None
    pf_deduction_preference: Optional[str] = "no"  # yes | no


class OverrideRequest(BaseModel):
    adjustment: int = Field(..., description="Points to add (+) or subtract (-)")
    reason: str = Field(..., min_length=5, description="Mandatory reason for override")
    overridden_by: str


class StatusUpdateRequest(BaseModel):
    status: str
    changed_by: str
    note: Optional[str] = ""

    @field_validator("status")
    @classmethod
    def status_must_be_valid(cls, v: str) -> str:
        if v not in VALID_STATUSES:
            raise ValueError(
                f"Invalid status '{v}'. Must be one of: {', '.join(sorted(VALID_STATUSES))}"
            )
        return v
