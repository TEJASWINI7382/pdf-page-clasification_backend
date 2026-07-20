from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from app.database import get_database
from app.models.models import (
    DocumentDoc, PageDoc, AIResultDoc, ChatMessageDoc, NotificationDoc, AuditLogDoc, normalize_doc
)
from app.schemas.schemas import (
    AIClassifyRequest, AISummaryResponse, AIRiskAnalysisResponse,
    AIChatRequest, AIChatMessageResponse, AISearchResponse, AISearchResultItem
)
from app.api.auth import get_current_user
from app.services.ai_service import ai_service

router = APIRouter(prefix="/ai", tags=["AI Engine"])

@router.get("/status")
@router.get("/status/")
async def get_ai_status(current_user: dict = Depends(get_current_user)):
    """
    Returns live verification status of the Groq API Key and response latency.
    """
    custom_key = current_user.get("custom_openai_key")
    return ai_service.test_key_status(custom_key)

@router.post("/classify")
async def classify_document(
    req: AIClassifyRequest,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc = await db.documents.find_one({"_id": req.document_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    pages_cursor = db.pages.find({"document_id": req.document_id}).sort("page_number", 1)
    pages = await pages_cursor.to_list(length=200)

    classified_count = 0
    for p in pages:
        existing_res = await db.ai_results.find_one({"page_id": p["_id"]})
        if not existing_res or req.force_reclassify:
            ai_out = ai_service.classify_page(
                p.get("page_number", 1),
                p.get("text_content", ""),
                current_user.get("custom_openai_key")
            )

            res_payload = {
                "document_type": ai_out.get("document_type", "Other"),
                "confidence": ai_out.get("confidence", 0.85),
                "reason": ai_out.get("reason", ""),
                "keywords": ai_out.get("keywords", []),
                "extracted_entities": ai_out.get("extracted_entities", {})
            }

            if existing_res:
                await db.ai_results.update_one({"_id": existing_res["_id"]}, {"$set": res_payload})
            else:
                ai_res_obj = AIResultDoc(
                    page_id=p["_id"],
                    **res_payload
                )
                await db.ai_results.insert_one(ai_res_obj.model_dump(by_alias=True))
            classified_count += 1

    await db.documents.update_one({"_id": req.document_id}, {"$set": {"status": "classified"}})

    audit_obj = AuditLogDoc(
        user_id=current_user["id"],
        action="AI_CLASSIFY",
        details=f"Classified {classified_count} pages for doc {req.document_id}"
    )
    await db.audit_logs.insert_one(audit_obj.model_dump(by_alias=True))

    return {"message": f"Successfully classified {classified_count} page(s).", "document_id": req.document_id}

@router.post("/summary", response_model=AISummaryResponse)
async def get_document_summary(
    req: dict,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc_id = req.get("document_id")
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id is required")

    doc = await db.documents.find_one({"_id": doc_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    pages_cursor = db.pages.find({"document_id": doc_id}).sort("page_number", 1)
    pages = await pages_cursor.to_list(length=200)

    full_text = "\n".join([p.get("text_content", "") for p in pages])
    summary_data = ai_service.generate_summary(full_text, current_user.get("custom_openai_key"))

    return {
        "document_id": doc_id,
        "plain_summary": summary_data.get("plain_summary", ""),
        "key_points": summary_data.get("key_points", []),
        "important_dates": summary_data.get("important_dates", []),
        "important_names": summary_data.get("important_names", []),
        "important_companies": summary_data.get("important_companies", []),
        "amounts": summary_data.get("amounts", [])
    }

@router.post("/risk-analysis", response_model=AIRiskAnalysisResponse)
async def get_risk_analysis(
    req: dict,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc_id = req.get("document_id")
    if not doc_id:
        raise HTTPException(status_code=400, detail="document_id is required")

    doc = await db.documents.find_one({"_id": doc_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    pages_cursor = db.pages.find({"document_id": doc_id}).sort("page_number", 1)
    pages = await pages_cursor.to_list(length=200)

    full_text = "\n".join([p.get("text_content", "") for p in pages])
    risk_data = ai_service.analyze_risks(full_text, current_user.get("custom_openai_key"))

    for p in pages:
        await db.ai_results.update_one(
            {"page_id": p["_id"]},
            {"$set": {"risk_analysis": risk_data}}
        )

    return {
        "document_id": doc_id,
        "total_risks_found": risk_data.get("total_risks_found", 0),
        "high_risk_count": risk_data.get("high_risk_count", 0),
        "medium_risk_count": risk_data.get("medium_risk_count", 0),
        "low_risk_count": risk_data.get("low_risk_count", 0),
        "risks": risk_data.get("risks", [])
    }

@router.post("/chat", response_model=AIChatMessageResponse)
async def chat_with_document(
    req: AIChatRequest,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc = await db.documents.find_one({"_id": req.document_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    user_msg_obj = ChatMessageDoc(
        user_id=current_user["id"],
        document_id=req.document_id,
        role="user",
        content=req.message
    )
    await db.chat_messages.insert_one(user_msg_obj.model_dump(by_alias=True))

    past_cursor = db.chat_messages.find({
        "document_id": req.document_id,
        "user_id": current_user["id"]
    }).sort("created_at", 1)
    past_messages = await past_cursor.to_list(length=100)

    conv_history = [{"role": m["role"], "content": m["content"]} for m in past_messages]

    pages_cursor = db.pages.find({"document_id": req.document_id}).sort("page_number", 1)
    pages = await pages_cursor.to_list(length=200)
    pages_data = [{"page_number": p["page_number"], "text_content": p.get("text_content", "")} for p in pages]

    ai_resp = ai_service.chat_with_document(
        query=req.message,
        pages=pages_data,
        conversation_history=conv_history,
        custom_api_key=current_user.get("custom_openai_key")
    )

    assistant_msg_obj = ChatMessageDoc(
        user_id=current_user["id"],
        document_id=req.document_id,
        role="assistant",
        content=ai_resp.get("answer", ""),
        page_references=ai_resp.get("page_references", [])
    )
    assistant_dict = assistant_msg_obj.model_dump(by_alias=True)
    await db.chat_messages.insert_one(assistant_dict)

    return normalize_doc(assistant_dict)

@router.get("/chat/{document_id}", response_model=List[AIChatMessageResponse])
async def get_chat_history(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    cursor = db.chat_messages.find({
        "document_id": document_id,
        "user_id": current_user["id"]
    }).sort("created_at", 1)
    messages = await cursor.to_list(length=200)
    return [normalize_doc(m) for m in messages]

@router.get("/search", response_model=AISearchResponse)
async def search_documents(
    q: str = Query(..., min_length=2),
    doc_type: Optional[str] = Query(None),
    min_confidence: Optional[float] = Query(None),
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    user_docs_cursor = db.documents.find({"user_id": current_user["id"]})
    user_docs = await user_docs_cursor.to_list(length=500)
    doc_map = {d["_id"]: d["filename"] for d in user_docs}
    user_doc_ids = list(doc_map.keys())

    pages_cursor = db.pages.find({
        "document_id": {"$in": user_doc_ids},
        "text_content": {"$regex": q, "$options": "i"}
    })
    pages = await pages_cursor.to_list(length=100)
    results = []

    for p in pages:
        res = await db.ai_results.find_one({"page_id": p["_id"]})
        if doc_type and res and res.get("document_type", "").lower() != doc_type.lower():
            continue
        if min_confidence and res and res.get("confidence", 0) < min_confidence:
            continue

        text = p.get("text_content", "")
        snippet_idx = text.lower().find(q.lower())
        start = max(0, snippet_idx - 50) if snippet_idx != -1 else 0
        end = min(len(text), snippet_idx + 150) if snippet_idx != -1 else min(len(text), 200)
        snippet = f"...{text[start:end]}..."

        results.append(AISearchResultItem(
            document_id=p["document_id"],
            filename=doc_map.get(p["document_id"], "Document"),
            page_number=p["page_number"],
            document_type=res.get("document_type", "Other") if res else "Other",
            confidence=res.get("confidence", 0.8) if res else 0.8,
            snippet=snippet
        ))

    return {
        "query": q,
        "total_matches": len(results),
        "results": results
    }
