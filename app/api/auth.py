import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from app.database import get_database
from app.models.models import (
    UserDoc, DocumentDoc, PageDoc, AIResultDoc, NotificationDoc, 
    UserSettingDoc, AuditLogDoc, normalize_doc
)
from app.schemas.schemas import (
    UserRegister, UserLogin, Token, TokenRefreshRequest, UserResponse,
    UserUpdate, PasswordChange, PasswordResetRequest, PasswordResetConfirm
)
from app.core.security import verify_password, get_password_hash, create_access_token, create_refresh_token, decode_token
from app.config import settings

router = APIRouter(prefix="/auth", tags=["Authentication"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    db = get_database()
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials or token expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    user = await db.users.find_one({"_id": user_id})
    if not user or not user.get("is_active", True):
        raise HTTPException(status_code=401, detail="User not found or account disabled")
    return normalize_doc(user)

@router.post("/register", response_model=UserResponse)
async def register_user(user_in: UserRegister):
    db = get_database()
    existing = await db.users.find_one({"email": user_in.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered")
    
    user_count = await db.users.count_documents({})
    role = "admin" if user_count == 0 else "user"

    user_obj = UserDoc(
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        role=role
    )
    user_dict = user_obj.model_dump(by_alias=True)
    await db.users.insert_one(user_dict)

    # Initialize default settings & welcome notification
    setting_obj = UserSettingDoc(user_id=user_obj.id)
    notif_obj = NotificationDoc(
        user_id=user_obj.id,
        title="Welcome to AI Document Intelligence!",
        message="Your account has been created successfully. Demo master agreement document auto-loaded.",
        category="success"
    )
    await db.user_settings.insert_one(setting_obj.model_dump(by_alias=True))
    await db.notifications.insert_one(notif_obj.model_dump(by_alias=True))

    # --- Seed Initial Demo PDF Document into MongoDB ---
    doc_id = str(uuid.uuid4())
    doc_obj = DocumentDoc(
        _id=doc_id,
        user_id=user_obj.id,
        filename="Enterprise_Master_Services_Agreement_2026.pdf",
        file_path=f"{settings.UPLOAD_DIR}/demo_agreement.pdf",
        file_size=245800,
        page_count=2,
        status="classified"
    )
    await db.documents.insert_one(doc_obj.model_dump(by_alias=True))

    # Page 1 (Contract)
    p1_id = str(uuid.uuid4())
    p1_obj = PageDoc(
        _id=p1_id,
        document_id=doc_id,
        page_number=1,
        text_content="SERVICES AGREEMENT & CONTRACT. This Agreement is entered into on 2026-05-15 between Acme Corp and Client Entity. Terms include total compensation of $45,000. SECTION 4: AUTO RENEWAL. This contract automatically renews for 12 months unless notice is provided 90 days in advance. SECTION 8: PENALTY CLAUSE. Late payment incurs a 2.5% monthly penalty.",
        thumbnail_path=None
    )
    await db.pages.insert_one(p1_obj.model_dump(by_alias=True))

    ai1_obj = AIResultDoc(
        page_id=p1_id,
        document_type="Contract",
        confidence=0.97,
        reason="Identified legal agreement structure, party names, terms & auto-renewal penalty clauses.",
        summary="Master services contract specifying $45,000 compensation, 90-day cancellation window, and 2.5% late payment penalty.",
        keywords=["contract", "agreement", "auto renewal", "penalty"],
        extracted_entities={
            "dates": ["2026-05-15"],
            "names": ["Acme Corp", "Client Entity"],
            "amounts": ["$45,000", "2.5%"]
        },
        risk_analysis={
            "total_risks_found": 2,
            "high_risk_count": 1,
            "medium_risk_count": 1,
            "low_risk_count": 0,
            "risks": [
                {
                    "clause_type": "Auto Renewal",
                    "severity": "High",
                    "description": "90-day advance notice required to prevent automatic 12-month extension.",
                    "recommendation": "Set calendar notification 90 days prior to expiry."
                },
                {
                    "clause_type": "Penalty Clauses",
                    "severity": "Medium",
                    "description": "2.5% monthly fee on late payments.",
                    "recommendation": "Verify accounts payable schedule."
                }
            ]
        }
    )
    await db.ai_results.insert_one(ai1_obj.model_dump(by_alias=True))

    # Page 2 (Invoice / Tax Document)
    p2_id = str(uuid.uuid4())
    p2_obj = PageDoc(
        _id=p2_id,
        document_id=doc_id,
        page_number=2,
        text_content="INVOICE #INV-2026-9012. Bill To: Client Entity. Invoice Date: 2026-06-01. Due Date: 2026-06-30. Subtotal: $15,000. Tax: $1,200. Total Balance Due: $16,200.",
        thumbnail_path=None
    )
    await db.pages.insert_one(p2_obj.model_dump(by_alias=True))

    ai2_obj = AIResultDoc(
        page_id=p2_id,
        document_type="Invoice",
        confidence=0.96,
        reason="Detected invoice number #INV-2026-9012, bill to details, and $16,200 balance due.",
        summary="Tax Invoice #INV-2026-9012 for $16,200 due on June 30, 2026.",
        keywords=["invoice", "bill", "tax", "balance due"],
        extracted_entities={
            "dates": ["2026-06-01", "2026-06-30"],
            "names": ["Client Entity"],
            "amounts": ["$15,000", "$1,200", "$16,200"]
        },
        risk_analysis={
            "total_risks_found": 0,
            "high_risk_count": 0,
            "medium_risk_count": 0,
            "low_risk_count": 0,
            "risks": []
        }
    )
    await db.ai_results.insert_one(ai2_obj.model_dump(by_alias=True))

    return normalize_doc(user_dict)

@router.post("/login", response_model=Token)
async def login(login_in: UserLogin):
    db = get_database()
    user = await db.users.find_one({"email": login_in.email})
    if not user or not verify_password(login_in.password, user.get("hashed_password", "")):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    if not user.get("is_active", True):
        raise HTTPException(status_code=400, detail="User account is inactive")

    user_id = user["_id"]
    access_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES * (24 if login_in.remember_me else 1))
    access_token = create_access_token({"sub": user_id, "role": user.get("role", "user")}, expires_delta=access_expires)
    refresh_token = create_refresh_token({"sub": user_id, "role": user.get("role", "user")})

    audit_obj = AuditLogDoc(user_id=user_id, action="USER_LOGIN", details=f"User {user['email']} logged in.")
    await db.audit_logs.insert_one(audit_obj.model_dump(by_alias=True))

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": int(access_expires.total_seconds())
    }

@router.post("/refresh", response_model=Token)
async def refresh_token(token_in: TokenRefreshRequest):
    db = get_database()
    payload = decode_token(token_in.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    
    user_id = payload.get("sub")
    user = await db.users.find_one({"_id": user_id})
    if not user or not user.get("is_active", True):
        raise HTTPException(status_code=401, detail="User inactive or missing")

    access_token = create_access_token({"sub": user_id, "role": user.get("role", "user")})
    new_refresh = create_refresh_token({"sub": user_id, "role": user.get("role", "user")})

    return {
        "access_token": access_token,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    }

@router.get("/profile", response_model=UserResponse)
async def get_profile(current_user: dict = Depends(get_current_user)):
    return current_user

@router.put("/profile", response_model=UserResponse)
async def update_profile(
    user_update: UserUpdate,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    update_data = {"updated_at": datetime.utcnow()}

    if user_update.full_name is not None:
        update_data["full_name"] = user_update.full_name
    if user_update.custom_openai_key is not None:
        update_data["custom_openai_key"] = user_update.custom_openai_key
    if user_update.avatar_url is not None:
        update_data["avatar_url"] = user_update.avatar_url

    await db.users.update_one({"_id": current_user["id"]}, {"$set": update_data})
    updated_user = await db.users.find_one({"_id": current_user["id"]})
    return normalize_doc(updated_user)

@router.put("/change-password")
async def change_password(
    pwd_in: PasswordChange,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    if not verify_password(pwd_in.current_password, current_user.get("hashed_password", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    
    new_hash = get_password_hash(pwd_in.new_password)
    await db.users.update_one({"_id": current_user["id"]}, {"$set": {"hashed_password": new_hash, "updated_at": datetime.utcnow()}})
    return {"message": "Password updated successfully"}

@router.post("/forgot-password")
async def forgot_password(req: PasswordResetRequest):
    db = get_database()
    user = await db.users.find_one({"email": req.email})
    if user:
        reset_tok = create_access_token({"sub": user["_id"], "type": "reset"}, expires_delta=timedelta(minutes=15))
        return {
            "message": f"Password reset instructions issued for {req.email}",
            "reset_token": reset_tok
        }
    return {"message": f"If an account with {req.email} exists, reset instructions have been sent."}

@router.post("/reset-password")
async def reset_password(req: PasswordResetConfirm):
    db = get_database()
    payload = decode_token(req.reset_token)
    if not payload or payload.get("type") != "reset":
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user = await db.users.find_one({"email": req.email})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    new_hash = get_password_hash(req.new_password)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"hashed_password": new_hash, "updated_at": datetime.utcnow()}})
    return {"message": "Password reset successful. You can now log in with your new password."}
