import os
import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from app.database import get_database
from app.models.models import ReportDoc, NotificationDoc, normalize_doc
from app.schemas.schemas import ReportResponse, NotificationResponse
from app.api.auth import get_current_user
from app.services.report_service import report_service

router = APIRouter(tags=["Reports & Notifications"])

@router.get("/reports", response_model=List[ReportResponse])
@router.get("/api/reports", response_model=List[ReportResponse])
@router.get("/api/v1/reports", response_model=List[ReportResponse])
async def get_reports(current_user: dict = Depends(get_current_user)):
    db = get_database()
    cursor = db.reports.find({"user_id": current_user["id"]}).sort("created_at", -1)
    reps = await cursor.to_list(length=100)
    return [normalize_doc(r) for r in reps]

@router.post("/reports/export", response_model=ReportResponse)
@router.post("/api/reports/export", response_model=ReportResponse)
@router.post("/api/v1/reports/export", response_model=ReportResponse)
async def generate_export_report(
    req: dict,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    export_format = req.get("format", "csv").lower() # 'csv', 'excel', 'pdf'
    report_title = req.get("title", f"Document Intelligence Audit - {export_format.upper()}")

    docs_cursor = db.documents.find({"user_id": current_user["id"]})
    docs = await docs_cursor.to_list(length=500)
    
    table_data = []
    pdf_rows = [["Filename", "Pages", "Status", "Top Class", "Risk Items"]]

    total_pages = 0
    total_risks = 0

    for d in docs:
        first_page = await db.pages.find_one({"document_id": d["_id"]}, sort=[("page_number", 1)])
        ai_res = await db.ai_results.find_one({"page_id": first_page["_id"]}) if first_page else None
        top_class = ai_res.get("document_type", "Other") if ai_res else "Other"

        pages_cursor = db.pages.find({"document_id": d["_id"]})
        doc_pages = await pages_cursor.to_list(length=500)
        risk_count = 0
        for p in doc_pages:
            res_item = await db.ai_results.find_one({"page_id": p["_id"]})
            if res_item and res_item.get("risk_analysis"):
                risk_count += res_item["risk_analysis"].get("total_risks_found", 0)

        total_pages += d.get("page_count", 0)
        total_risks += risk_count

        table_data.append({
            "Document ID": d["_id"],
            "Filename": d["filename"],
            "File Size (Bytes)": d["file_size"],
            "Page Count": d["page_count"],
            "Status": d["status"],
            "Primary Classification": top_class,
            "Total Risks Found": risk_count,
            "Created At": d["created_at"].strftime("%Y-%m-%d %H:%M:%S") if isinstance(d["created_at"], str) == False else str(d["created_at"])
        })

        pdf_rows.append([
            d["filename"][:20],
            str(d["page_count"]),
            d["status"],
            top_class,
            str(risk_count)
        ])

    filename = f"report_{export_format}_{str(uuid.uuid4())[:8]}.{ 'xlsx' if export_format == 'excel' else export_format }"

    if export_format == "excel":
        file_path = report_service.generate_excel_report(table_data, filename)
    elif export_format == "pdf":
        summary_stats = {
            "total_documents": len(docs),
            "total_pages": total_pages,
            "high_risks": total_risks
        }
        file_path = report_service.generate_pdf_report(report_title, summary_stats, pdf_rows, filename)
    else:
        file_path = report_service.generate_csv_report(table_data, filename)

    report_obj = ReportDoc(
        user_id=current_user["id"],
        title=report_title,
        report_type=export_format,
        file_path=file_path
    )
    rep_dict = report_obj.model_dump(by_alias=True)
    await db.reports.insert_one(rep_dict)

    return normalize_doc(rep_dict)

@router.get("/reports/download/{report_id}")
@router.get("/api/reports/download/{report_id}")
@router.get("/api/v1/reports/download/{report_id}")
async def download_report(
    report_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    rep = await db.reports.find_one({"_id": report_id, "user_id": current_user["id"]})
    if not rep or not os.path.exists(rep.get("file_path", "")):
        raise HTTPException(status_code=404, detail="Report file not found")
    return FileResponse(rep["file_path"], filename=os.path.basename(rep["file_path"]))

@router.get("/notifications", response_model=List[NotificationResponse])
@router.get("/api/notifications", response_model=List[NotificationResponse])
@router.get("/api/v1/notifications", response_model=List[NotificationResponse])
async def get_notifications(current_user: dict = Depends(get_current_user)):
    db = get_database()
    cursor = db.notifications.find({"user_id": current_user["id"]}).sort("created_at", -1)
    notifs = await cursor.to_list(length=100)
    return [normalize_doc(n) for n in notifs]

@router.put("/notifications/{notification_id}/read")
@router.put("/api/notifications/{notification_id}/read")
@router.put("/api/v1/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = get_database()
    await db.notifications.update_one(
        {"_id": notification_id, "user_id": current_user["id"]},
        {"$set": {"is_read": True}}
    )
    return {"message": "Notification marked as read"}
