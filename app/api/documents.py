import os
import shutil
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import FileResponse
from app.database import get_database
from app.models.models import DocumentDoc, PageDoc, AIResultDoc, NotificationDoc, AuditLogDoc, normalize_doc
from app.schemas.schemas import DocumentResponse, DocumentDetailResponse, UploadResponse
from app.api.auth import get_current_user
from app.services.pdf_service import pdf_service
from app.services.ai_service import ai_service
from app.config import settings

router = APIRouter(prefix="/documents", tags=["Documents"])

@router.post("/upload", response_model=UploadResponse)
@router.post("/upload/", response_model=UploadResponse)
async def upload_documents(
    files: List[UploadFile] = File(...),
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    uploaded_docs = []
    user_id = current_user["id"]
    user_upload_dir = os.path.join(settings.UPLOAD_DIR, user_id)
    os.makedirs(user_upload_dir, exist_ok=True)

    for file in files:
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(status_code=400, detail=f"File '{file.filename}' is not a valid PDF")

        doc_id = str(uuid.uuid4())
        dest_filename = f"{doc_id}_{file.filename}"
        file_path = os.path.join(user_upload_dir, dest_filename).replace("\\", "/")

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = os.path.getsize(file_path)
        if file_size > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
            os.remove(file_path)
            raise HTTPException(status_code=400, detail=f"File '{file.filename}' exceeds max size limit of {settings.MAX_FILE_SIZE_MB}MB")

        doc_obj = DocumentDoc(
            _id=doc_id,
            user_id=user_id,
            filename=file.filename,
            file_path=file_path,
            file_size=file_size,
            status="processing"
        )
        doc_dict = doc_obj.model_dump(by_alias=True)
        await db.documents.insert_one(doc_dict)

        # Extract Pages & Render Thumbnails
        thumb_dir = os.path.join(user_upload_dir, "thumbnails", doc_id)
        try:
            pages_extracted = pdf_service.extract_pages_and_thumbnails(file_path, thumb_dir)
            await db.documents.update_one({"_id": doc_id}, {"$set": {"page_count": len(pages_extracted)}})
            doc_dict["page_count"] = len(pages_extracted)

            for p_info in pages_extracted:
                page_obj = PageDoc(
                    document_id=doc_id,
                    page_number=p_info["page_number"],
                    text_content=p_info["text_content"],
                    thumbnail_path=p_info["thumbnail_path"]
                )
                page_dict = page_obj.model_dump(by_alias=True)
                await db.pages.insert_one(page_dict)

                # Classify Page with AI
                ai_output = ai_service.classify_page(
                    page_number=p_info["page_number"],
                    text_content=p_info["text_content"],
                    custom_api_key=current_user.get("custom_openai_key")
                )

                ai_res_obj = AIResultDoc(
                    page_id=page_obj.id,
                    document_type=ai_output.get("document_type", "Other"),
                    confidence=ai_output.get("confidence", 0.8),
                    reason=ai_output.get("reason", ""),
                    keywords=ai_output.get("keywords", []),
                    extracted_entities=ai_output.get("extracted_entities", {}),
                    risk_analysis={}
                )
                await db.ai_results.insert_one(ai_res_obj.model_dump(by_alias=True))

            await db.documents.update_one({"_id": doc_id}, {"$set": {"status": "classified"}})
            doc_dict["status"] = "classified"
            uploaded_docs.append(normalize_doc(doc_dict))

        except Exception as e:
            await db.documents.update_one({"_id": doc_id}, {"$set": {"status": "error"}})
            print(f"Error processing upload '{file.filename}': {e}")
            raise HTTPException(status_code=500, detail=f"PDF extraction error: {str(e)}")

    notif_obj = NotificationDoc(
        user_id=user_id,
        title="Upload & AI Processing Complete",
        message=f"Successfully processed {len(uploaded_docs)} PDF document(s).",
        category="success"
    )
    audit_obj = AuditLogDoc(
        user_id=user_id,
        action="DOCUMENT_UPLOAD",
        details=f"Uploaded {len(uploaded_docs)} documents."
    )
    await db.notifications.insert_one(notif_obj.model_dump(by_alias=True))
    await db.audit_logs.insert_one(audit_obj.model_dump(by_alias=True))

    return {
        "message": f"Successfully uploaded and classified {len(uploaded_docs)} file(s).",
        "documents": uploaded_docs
    }

@router.get("", response_model=List[DocumentResponse])
@router.get("/", response_model=List[DocumentResponse])
async def list_documents(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    query = {"user_id": current_user["id"]}

    if search:
        query["filename"] = {"$regex": search, "$options": "i"}
    if status_filter:
        query["status"] = status_filter

    cursor = db.documents.find(query).sort("created_at", -1)
    docs = await cursor.to_list(length=100)
    return [normalize_doc(d) for d in docs]

@router.get("/{document_id}", response_model=DocumentDetailResponse)
@router.get("/{document_id}/", response_model=DocumentDetailResponse)
async def get_document_details(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc = await db.documents.find_one({"_id": document_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    pages_cursor = db.pages.find({"document_id": document_id}).sort("page_number", 1)
    pages = await pages_cursor.to_list(length=200)

    pages_response = []
    for p in pages:
        p_norm = normalize_doc(p)
        ai_res = await db.ai_results.find_one({"page_id": p["_id"]})
        p_norm["ai_result"] = normalize_doc(ai_res) if ai_res else None
        pages_response.append(p_norm)

    doc_norm = normalize_doc(doc)
    doc_norm["pages"] = pages_response
    return doc_norm

@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc = await db.documents.find_one({"_id": document_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if os.path.exists(doc.get("file_path", "")):
        try:
            os.remove(doc["file_path"])
        except Exception as e:
            print(f"File delete error: {e}")

    pages_cursor = db.pages.find({"document_id": document_id})
    pages = await pages_cursor.to_list(length=500)
    page_ids = [p["_id"] for p in pages]

    await db.ai_results.delete_many({"page_id": {"$in": page_ids}})
    await db.pages.delete_many({"document_id": document_id})
    await db.chat_messages.delete_many({"document_id": document_id})
    await db.documents.delete_one({"_id": document_id})

    audit_obj = AuditLogDoc(user_id=current_user["id"], action="DOCUMENT_DELETE", details=f"Deleted document {document_id}")
    await db.audit_logs.insert_one(audit_obj.model_dump(by_alias=True))

    return {"message": "Document deleted successfully"}

@router.get("/{document_id}/download")
async def download_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    doc = await db.documents.find_one({"_id": document_id, "user_id": current_user["id"]})
    if not doc or not os.path.exists(doc.get("file_path", "")):
        raise HTTPException(status_code=404, detail="File not found on storage")
    return FileResponse(doc["file_path"], filename=doc["filename"], media_type="application/pdf")
