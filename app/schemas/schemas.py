from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, EmailStr, Field

# --- Auth Schemas ---
class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str
    remember_me: bool = False

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int

class TokenRefreshRequest(BaseModel):
    refresh_token: str

class TokenPayload(BaseModel):
    sub: Optional[str] = None
    role: Optional[str] = "user"
    type: Optional[str] = "access"

class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    custom_openai_key: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    custom_openai_key: Optional[str] = None
    avatar_url: Optional[str] = None

class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)

class PasswordResetRequest(BaseModel):
    email: EmailStr

class PasswordResetConfirm(BaseModel):
    email: EmailStr
    reset_token: str
    new_password: str = Field(..., min_length=6)

# --- Document & AI Schemas ---
class AIResultResponse(BaseModel):
    id: str
    page_id: str
    document_type: str
    confidence: float
    reason: Optional[str] = None
    summary: Optional[str] = None
    keywords: List[str] = []
    extracted_entities: Dict[str, Any] = {}
    risk_analysis: Dict[str, Any] = {}
    created_at: datetime

    class Config:
        from_attributes = True

class PageResponse(BaseModel):
    id: str
    document_id: str
    page_number: int
    text_content: Optional[str] = None
    thumbnail_path: Optional[str] = None
    ai_result: Optional[AIResultResponse] = None

    class Config:
        from_attributes = True

class DocumentResponse(BaseModel):
    id: str
    filename: str
    file_size: int
    page_count: int
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class DocumentDetailResponse(DocumentResponse):
    file_path: str
    pages: List[PageResponse] = []

class UploadResponse(BaseModel):
    message: str
    documents: List[DocumentResponse]

# --- AI Feature Requests & Responses ---
class AIClassifyRequest(BaseModel):
    document_id: str
    force_reclassify: bool = False

class AISummaryResponse(BaseModel):
    document_id: str
    plain_summary: str
    key_points: List[str]
    important_dates: List[str]
    important_names: List[str]
    important_companies: List[str]
    amounts: List[str]

class RiskItem(BaseModel):
    clause_type: str # Penalty, Auto-Renewal, Liability, Termination, Confidentiality, Late Payment
    severity: str # High, Medium, Low
    description: str
    recommendation: str

class AIRiskAnalysisResponse(BaseModel):
    document_id: str
    total_risks_found: int
    high_risk_count: int
    medium_risk_count: int
    low_risk_count: int
    risks: List[RiskItem]

class AIChatRequest(BaseModel):
    document_id: str
    message: str

class AIChatMessageResponse(BaseModel):
    id: str
    role: str
    content: str
    page_references: List[int] = []
    created_at: datetime

class AISearchResultItem(BaseModel):
    document_id: str
    filename: str
    page_number: int
    document_type: str
    confidence: float
    snippet: str

class AISearchResponse(BaseModel):
    query: str
    total_matches: int
    results: List[AISearchResultItem]

# --- Reports & Analytics ---
class ReportResponse(BaseModel):
    id: str
    title: str
    report_type: str
    file_path: str
    created_at: datetime

    class Config:
        from_attributes = True

class NotificationResponse(BaseModel):
    id: str
    title: str
    message: str
    category: str
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True

class UserSettingResponse(BaseModel):
    theme: str
    language: str
    notify_email: bool
    model_name: str

    class Config:
        from_attributes = True

class UserSettingUpdate(BaseModel):
    theme: Optional[str] = None
    language: Optional[str] = None
    notify_email: Optional[bool] = None
    model_name: Optional[str] = None

class AdminStatsResponse(BaseModel):
    total_users: int
    total_documents: int
    total_pages_processed: int
    high_risk_documents_count: int
    avg_processing_time_sec: float
    document_type_distribution: Dict[str, int]
    monthly_analytics: List[Dict[str, Any]]

class AuditLogResponse(BaseModel):
    id: str
    user_id: Optional[str] = None
    action: str
    resource: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
