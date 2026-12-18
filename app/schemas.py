import json
from datetime import datetime
from typing import Optional, Any, List
from pydantic import BaseModel, EmailStr, Field, field_validator


# ─── Auth Schemas ────────────────────────────────────────────────────────────

class UserRegister(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    register_token: Optional[str] = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    is_admin: Optional[bool] = False
    preferences_json: Optional[Any] = {}
    created_at: datetime

    @field_validator("preferences_json", mode="before")
    @classmethod
    def parse_prefs(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return {}
        return v or {}

    class Config:
        from_attributes = True


class UserPreferencesUpdate(BaseModel):
    allow_bold_text: Optional[bool] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ─── OTP Schemas (Register, Login, Password Reset) ───────────────────────────

class RegisterOTPRequest(BaseModel):
    email: EmailStr


class RegisterOTPVerify(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=4, max_length=10)


class RegisterTokenResponse(BaseModel):
    register_token: str
    message: str = "Email verified successfully"


class LoginOTPRequest(BaseModel):
    email: EmailStr


class LoginOTPVerify(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=4, max_length=10)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class VerifyResetOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=4, max_length=10)


class ResetPasswordRequest(BaseModel):
    reset_token: str
    new_password: str = Field(..., min_length=6, max_length=128)


class ProfileVerifyResetOTPRequest(BaseModel):
    otp: str = Field(..., min_length=4, max_length=10)


class ProfileResetPasswordRequest(BaseModel):
    reset_token: str
    new_password: str = Field(..., min_length=6, max_length=128)


class MessageResponse(BaseModel):
    message: str


class ResetTokenResponse(BaseModel):
    reset_token: str
    message: str = "OTP verified successfully"


# ─── Resume Schemas ──────────────────────────────────────────────────────────

class ResumeBase(BaseModel):
    name: str = "Untitled Resume"
    header_json: Any = {}
    settings_json: Any = {}
    sections_json: Any = []


class ResumeCreate(ResumeBase):
    template_key: Optional[str] = None
    template_id: Optional[int] = None


class ResumeUpdate(BaseModel):
    name: Optional[str] = None
    header_json: Optional[Any] = None
    settings_json: Optional[Any] = None
    sections_json: Optional[Any] = None
    # Job targeting fields
    target_job_title: Optional[str] = None
    target_company: Optional[str] = None
    target_job_description: Optional[str] = None
    target_ats_score: Optional[float] = None
    jd_analysis_json: Optional[Any] = {}


class ResumeSummary(BaseModel):
    id: int
    user_id: int
    name: str
    created_at: datetime
    updated_at: datetime
    section_count: Optional[int] = 0
    # Job targeting
    target_job_title: Optional[str] = None
    target_company: Optional[str] = None
    target_ats_score: Optional[float] = None
    is_primary: Optional[bool] = False
    is_locked: Optional[bool] = False
    parent_resume_id: Optional[int] = None

    class Config:
        from_attributes = True


class ResumeDetail(BaseModel):
    id: int
    user_id: int
    name: str
    header_json: Any
    settings_json: Any
    sections_json: Any
    created_at: datetime
    updated_at: datetime
    # Job targeting
    target_job_title: Optional[str] = None
    target_company: Optional[str] = None
    target_job_description: Optional[str] = None
    target_ats_score: Optional[float] = None
    jd_analysis_json: Optional[Any] = {}
    is_primary: Optional[bool] = False
    is_locked: Optional[bool] = False
    parent_resume_id: Optional[int] = None

    class Config:
        from_attributes = True


# ─── Resume Clone Request ─────────────────────────────────────────────────────

class ResumeCloneRequest(BaseModel):
    new_name: Optional[str] = None
    target_job_title: Optional[str] = None
    target_company: Optional[str] = None
    target_job_description: Optional[str] = None
    target_ats_score: Optional[float] = None
    jd_analysis_json: Optional[Any] = {}
    # When workspace slots are full, retarget the source as Master instead of creating a copy.
    apply_to_existing: Optional[bool] = False


# ─── User Template Schemas ───────────────────────────────────────────────────

class TemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    settings_json: Any = {}
    header_style_json: Any = {}
    section_defaults_json: Any = {}
    section_schema_json: Optional[Any] = {}
    schema_version: Optional[int] = 1


class TemplateOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    name: str
    description: Optional[str] = None
    template_key: Optional[str] = None
    settings_json: Any
    header_style_json: Any
    section_defaults_json: Any
    section_schema_json: Optional[Any] = {}
    schema_version: Optional[int] = 1
    is_global: bool = False
    min_plan_tier: str = "free"
    badge: Optional[str] = None
    category: Optional[str] = None
    display_order: int = 0
    is_active: bool = True
    created_at: datetime

    class Config:
        from_attributes = True


class AdminTemplateCreate(BaseModel):
    template_key: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = None
    badge: Optional[str] = None
    min_plan_tier: str = "free"  # "free", "day_pass", "pro_monthly"
    settings_json: Any = {}
    header_style_json: Any = {}
    section_defaults_json: Any = {}
    section_schema_json: Optional[Any] = {}
    schema_version: Optional[int] = 1
    display_order: int = 0
    is_active: bool = True


class AdminTemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    badge: Optional[str] = None
    min_plan_tier: Optional[str] = None
    settings_json: Optional[Any] = None
    header_style_json: Optional[Any] = None
    section_defaults_json: Optional[Any] = None
    section_schema_json: Optional[Any] = None
    schema_version: Optional[int] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None


class PlanTierConfigOut(BaseModel):
    id: int
    tier_key: str
    name: str
    tagline: Optional[str] = None
    badge: Optional[str] = None
    base_price_inr: int
    discount_price_inr: int
    discount_percent: int
    billing_period_text: str
    duration_days: Optional[int] = None
    resume_limit: int
    export_limit: int
    wiser_ai_limit: int
    wiser_job_help_limit: int
    wiser_ats_limit: int
    custom_template_limit: int
    premium_templates_allowed: int
    features: List[str] = []
    is_active: bool
    is_archived: bool = False
    display_order: int

    class Config:
        from_attributes = True


class PlanTierConfigCreate(BaseModel):
    tier_key: str
    name: str
    tagline: Optional[str] = None
    badge: Optional[str] = None
    base_price_inr: int = 0
    discount_price_inr: Optional[int] = None
    discount_percent: Optional[int] = 0
    billing_period_text: str = ""
    duration_days: Optional[int] = None
    resume_limit: int = 1
    export_limit: int = 5
    wiser_ai_limit: int = 10
    wiser_job_help_limit: Optional[int] = None
    wiser_ats_limit: Optional[int] = None
    custom_template_limit: int = 1
    premium_templates_allowed: int = 1
    features: List[str] = []
    is_active: bool = True
    is_archived: bool = False
    display_order: int = 0


class PlanTierConfigUpdate(BaseModel):
    name: Optional[str] = None
    tagline: Optional[str] = None
    badge: Optional[str] = None
    base_price_inr: Optional[int] = None
    discount_price_inr: Optional[int] = None
    discount_percent: Optional[int] = None
    billing_period_text: Optional[str] = None
    duration_days: Optional[int] = None
    resume_limit: Optional[int] = None
    export_limit: Optional[int] = None
    wiser_ai_limit: Optional[int] = None
    wiser_job_help_limit: Optional[int] = None
    wiser_ats_limit: Optional[int] = None
    custom_template_limit: Optional[int] = None
    premium_templates_allowed: Optional[int] = None
    features: Optional[List[str]] = None
    is_active: Optional[bool] = None
    is_archived: Optional[bool] = None
    display_order: Optional[int] = None



# ─── Export Schemas ──────────────────────────────────────────────────────────

class ExportPDFRequest(BaseModel):
    resume_id: Optional[int] = None
    name: str = "Resume"
    html: str


class ExportImageRequest(BaseModel):
    resume_id: Optional[int] = None
    name: str = "Resume"
    html: str


class ExportHTMLRequest(BaseModel):
    resume_id: Optional[int] = None
    name: str = "Resume"
    html: str


class ExportedResumeOut(BaseModel):
    id: int
    resume_id: Optional[int]
    resume_name: str
    file_type: str
    file_name: str
    download_name: Optional[str] = None
    file_size: int
    target_job_title: Optional[str] = None
    target_company: Optional[str] = None
    template_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ─── JD & ATS Analysis Schemas ───────────────────────────────────────────────

class JDAnalyzeRequest(BaseModel):
    resume_id: Optional[int] = None
    job_description: str
    current_resume_override: Optional[Any] = None
    include_all_user_resumes: Optional[bool] = False
    applied_bullet_ids: Optional[List[str]] = None
    template_key: Optional[str] = None
    force_refresh: Optional[bool] = False
    client_signature: Optional[str] = None


class ATSAnalyzeRequest(BaseModel):
    """Request payload for standalone Wiser ATS audit (no JD required)."""
    resume_id: Optional[int] = None
    current_resume_override: Optional[Any] = None
    applied_bullet_ids: Optional[List[str]] = None
    template_key: Optional[str] = None
    force_refresh: Optional[bool] = False
    client_signature: Optional[str] = None


class InlineEditRequest(BaseModel):
    """Ultra-low-token Ctrl+L in-place quick edit request."""
    text: str = Field(..., min_length=1, max_length=3000)
    instruction: str = Field(..., min_length=1, max_length=350)
    mode: str = "plain_text"  # "plain_text" | "rich_text"
    section_title: Optional[str] = ""
    resume_id: Optional[int] = None


class InlineObjectEditRequest(BaseModel):
    """Whole-object quick edit request for rigid structured entries."""
    item: dict
    section_type: str = "experience"
    instruction: str = Field(..., min_length=1, max_length=350)
    section_title: Optional[str] = ""
    resume_id: Optional[int] = None


class WiserRefineRequest(BaseModel):
    """Cooperative clarification request: refine one proposal using user-confirmed answers."""
    resume_id: Optional[int] = None
    proposal: Any
    answers: dict
    job_description: Optional[str] = None
    current_resume_override: Optional[Any] = None


# ─── Usage Stats Schema ───────────────────────────────────────────────────────

class UsageStats(BaseModel):
    # Active resources currently in workspace
    resume_count: int = 0
    template_count: int = 0
    export_count: int = 0
    targeted_resume_count: int = 0

    # Lifetime total resources created (including soft-deleted)
    total_resumes_generated: int = 0
    total_templates_created: int = 0
    total_exports_generated: int = 0

    # Wiser AI Layer metrics (subscriptions & quota enforcement)
    jd_analyses_count: int = 0          # Alias for wiser_job_helps_count
    wiser_job_helps_count: int = 0      # Wiser Job Help (JD + ATS match runs)
    wiser_ats_checks_count: int = 0     # Wiser ATS (Standalone ATS checks)
    wiser_total_invocations: int = 0    # Grand total AI actions in selected period

    # Date Range & Billing Cycle metadata
    period: str = "all"                 # "this_billing" | "prev_billing" | "last_3_months" | "all"
    period_label: str = "All Time"
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None

    # Resources generated strictly within the selected duration
    period_resumes_created: int = 0
    period_templates_created: int = 0
    period_exports_generated: int = 0


# ─── Payment & Subscription Schemas ──────────────────────────────────────────

class CreateOrderRequest(BaseModel):
    plan_type: str  # "day_pass" | "pro_monthly"


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class PlanStatusResponse(BaseModel):
    plan_type: str
    plan_name: str
    status: str
    is_admin: bool
    started_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    limits: dict
    usage: dict
    remaining: Optional[dict] = None
    features: List[str]


# ─── Admin Schemas ───────────────────────────────────────────────────────────

class AdminLoginRequest(BaseModel):
    username_or_email: str
    password: str


class AdminResetSelfPassword(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, max_length=128)
    new_email: Optional[EmailStr] = None
    new_name: Optional[str] = None

class AdminUserCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    is_admin: Optional[bool] = False
    plan_type: Optional[str] = "free"


class AdminUserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    is_admin: Optional[bool] = None
    plan_type: Optional[str] = None


class MetricStat(BaseModel):
    total: int = 0
    avg_per_user: float = 0.0
    max_per_user: int = 0
    min_per_user: int = 0


class AdminInsightsResponse(BaseModel):
    total_users: int = 0
    active_plans: dict = {}
    ai_usage: dict = {}
    exports: MetricStat
    custom_templates: MetricStat
    resumes: MetricStat
    branched_resumes: MetricStat
    lifetime_wiser_invocations: int = 0
    environment: Optional[str] = "development"
    database_type: Optional[str] = "sqlite"


# ─── Feedback Schemas (In-house & Scalable) ──────────────────────────────────

class FeedbackCreate(BaseModel):
    category: str = Field(default="pilot_feedback", max_length=50)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    title: Optional[str] = Field(default=None, max_length=255)
    message: str = Field(..., min_length=5, max_length=5000)
    email: Optional[EmailStr] = None
    metadata_json: Optional[Any] = {}
    website_hp: Optional[str] = None  # Honeypot spam trap (must remain empty)


class FeedbackOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    category: str
    rating: Optional[int] = None
    title: Optional[str] = None
    message: str
    email: Optional[str] = None
    metadata_json: Optional[Any] = {}
    status: str
    admin_notes: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @field_validator("metadata_json", mode="before")
    @classmethod
    def parse_meta(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return {}
        return v or {}

    class Config:
        from_attributes = True


class FeedbackAdminUpdate(BaseModel):
    status: Optional[str] = Field(default=None, max_length=50)
    admin_notes: Optional[str] = None


class FeedbackListResponse(BaseModel):
    items: List[FeedbackOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class FeedbackStats(BaseModel):
    total: int
    new_count: int
    reviewed_count: int
    resolved_count: int
    avg_rating: Optional[float] = None
    by_category: dict = {}
    by_status: dict = {}


# ─── Custom Section Schema Schemas ───────────────────────────────────────────

class CustomSectionSchemaCreate(BaseModel):
    section_key: str = Field(..., min_length=2, max_length=100)
    label: str = Field(..., min_length=1, max_length=150)
    icon: Optional[str] = "FileText"
    description: Optional[str] = None
    is_repeatable: bool = True
    fields_json: Any = []
    display_order: int = 0
    is_active: bool = True


class CustomSectionSchemaUpdate(BaseModel):
    label: Optional[str] = None
    icon: Optional[str] = None
    description: Optional[str] = None
    is_repeatable: Optional[bool] = None
    fields_json: Optional[Any] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None


class CustomSectionSchemaOut(BaseModel):
    id: int
    section_key: str
    label: str
    icon: str
    description: Optional[str] = None
    is_repeatable: bool
    fields_json: Any
    is_active: bool
    display_order: int
    created_at: datetime
    updated_at: datetime

    @field_validator("fields_json", mode="before")
    @classmethod
    def parse_fields(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return []
        return v or []

    class Config:
        from_attributes = True


# ─── Blog Post Schemas ────────────────────────────────────────────────────────

class BlogPostBase(BaseModel):
    title: str = Field(..., min_length=3, max_length=300)
    slug: Optional[str] = Field(None, max_length=200)
    summary: str
    content_html: str
    content_json: Optional[str] = None
    cover_image_url: Optional[str] = None
    author_name: str = 'PageWise Editorial'
    author_role: Optional[str] = 'Career & Engineering Lead'
    tags: List[str] = []
    reading_time_minutes: int = 5
    is_published: bool = False


class BlogPostCreate(BlogPostBase):
    pass


class BlogPostUpdate(BaseModel):
    title: Optional[str] = None
    slug: Optional[str] = None
    summary: Optional[str] = None
    content_html: Optional[str] = None
    content_json: Optional[str] = None
    cover_image_url: Optional[str] = None
    author_name: Optional[str] = None
    author_role: Optional[str] = None
    tags: Optional[List[str]] = None
    reading_time_minutes: Optional[int] = None
    is_published: Optional[bool] = None


class BlogPostSummaryOut(BaseModel):
    id: int
    slug: str
    title: str
    summary: str
    cover_image_url: Optional[str] = None
    author_name: str
    author_role: Optional[str] = None
    tags: List[str] = []
    reading_time_minutes: int
    views_count: int
    is_published: bool
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BlogPostOut(BlogPostSummaryOut):
    content_html: str
    content_json: Optional[str] = None


class BlogListResponse(BaseModel):
    items: List[BlogPostSummaryOut]
    total: int
    page: int
    limit: int
    total_pages: int
