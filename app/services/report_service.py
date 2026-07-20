import os
import pandas as pd
from typing import List, Dict, Any
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from app.config import settings

class ReportGenerationService:
    @staticmethod
    def generate_csv_report(data: List[Dict[str, Any]], filename: str) -> str:
        filepath = os.path.join(settings.REPORT_DIR, filename)
        df = pd.DataFrame(data)
        df.to_csv(filepath, index=False)
        return filepath.replace("\\", "/")

    @staticmethod
    def generate_excel_report(data: List[Dict[str, Any]], filename: str) -> str:
        filepath = os.path.join(settings.REPORT_DIR, filename)
        df = pd.DataFrame(data)
        df.to_excel(filepath, index=False, engine="openpyxl")
        return filepath.replace("\\", "/")

    @staticmethod
    def generate_pdf_report(title: str, summary_stats: Dict[str, Any], rows: List[List[str]], filename: str) -> str:
        filepath = os.path.join(settings.REPORT_DIR, filename)
        doc = SimpleDocTemplate(filepath, pagesize=letter)
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            'DocTitle',
            parent=styles['Heading1'],
            fontSize=20,
            textColor=colors.HexColor("#1e293b"),
            spaceAfter=15
        )
        body_style = styles['Normal']

        story = []
        story.append(Paragraph(title, title_style))
        story.append(Paragraph(f"Generated On: 2026-07-21 | System Audit Report", body_style))
        story.append(Spacer(1, 15))

        # Add stats summary text
        stats_text = f"<b>Total Documents:</b> {summary_stats.get('total_documents', 0)} | " \
                     f"<b>Pages Analyzed:</b> {summary_stats.get('total_pages', 0)} | " \
                     f"<b>High Risk Items:</b> {summary_stats.get('high_risks', 0)}"
        story.append(Paragraph(stats_text, body_style))
        story.append(Spacer(1, 15))

        # Table data
        if rows:
            t = Table(rows)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0f172a')),
                ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
                ('ALIGN', (0,0), (-1,-1), 'LEFT'),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('FONTSIZE', (0,0), (-1,0), 10),
                ('BOTTOMPADDING', (0,0), (-1,0), 8),
                ('BACKGROUND', (0,1), (-1,-1), colors.HexColor('#f8fafc')),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
            ]))
            story.append(t)

        doc.build(story)
        return filepath.replace("\\", "/")

report_service = ReportGenerationService()
