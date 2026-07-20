import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

def generate_uuid() -> str:
    return str(uuid.uuid4())

class UserDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    email: str
    hashed_password: str
    full_name: str = "User"
    role: str = "user" # 'user' or 'admin'
    is_active: bool = True
    custom_openai_key: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class DocumentDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    user_id: str
    filename: str
    file_path: str
    file_size: int
    page_count: int = 0
    status: str = "uploaded" # uploaded, processing, classified, error
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class PageDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    document_id: str
    page_number: int
    text_content: Optional[str] = None
    thumbnail_path: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class AIResultDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    page_id: str
    document_type: str = "Other"
    confidence: float = 0.85
    reason: Optional[str] = None
    summary: Optional[str] = None
    keywords: List[str] = []
    extracted_entities: Dict[str, Any] = {}
    risk_analysis: Dict[str, Any] = {}
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class ChatMessageDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    user_id: str
    document_id: str
    role: str # 'user' or 'assistant'
    content: str
    page_references: List[int] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class ReportDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    user_id: str
    title: str
    report_type: str # 'csv', 'excel', 'pdf'
    file_path: str
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class NotificationDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    user_id: str
    title: str
    message: str
    category: str = "info" # 'info', 'success', 'warning', 'error'
    is_read: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class UserSettingDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    user_id: str
    theme: str = "dark"
    language: str = "en"
    notify_email: bool = True
    model_name: str = "llama-3.3-70b-versatile"
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

class AuditLogDoc(BaseModel):
    id: str = Field(default_factory=generate_uuid, alias="_id")
    user_id: Optional[str] = None
    action: str
    resource: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True

def normalize_doc(doc: Any) -> Any:
    """
    Recursively normalizes MongoDB documents by converting ObjectIds to string
    and mapping _id to id to ensure 100% JSON compatibility with Pydantic and FastAPI.
    """
    if doc is None:
        return None
    if isinstance(doc, list):
        return [normalize_doc(item) for item in doc]
    if isinstance(doc, dict):
        d = dict(doc)
        if "_id" in d:
            d["id"] = str(d["_id"])
            d["_id"] = str(d["_id"])
        elif "id" in d:
            d["id"] = str(d["id"])
        
        for k, v in list(d.items()):
            if type(v).__name__ == "ObjectId":
                d[k] = str(v)
            elif isinstance(v, (dict, list)):
                d[k] = normalize_doc(v)
        return d
    return doc
