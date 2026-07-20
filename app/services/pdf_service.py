import os
import fitz  # PyMuPDF
import pdfplumber
from PIL import Image
import pytesseract
from typing import List, Dict, Any
from app.config import settings

if settings.TESSERACT_CMD and os.path.exists(settings.TESSERACT_CMD):
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

class PDFProcessingService:
    @staticmethod
    def extract_pages_and_thumbnails(pdf_path: str, output_dir: str) -> List[Dict[str, Any]]:
        """
        Multi-tier extraction engine:
        1. PyMuPDF standard text
        2. PyMuPDF text block & layout analysis
        3. pdfplumber layout extraction
        4. Tesseract OCR image fallback for scanned/image PDFs
        """
        os.makedirs(output_dir, exist_ok=True)
        pages_data = []

        try:
            doc = fitz.open(pdf_path)
            plumber_doc = None
            try:
                plumber_doc = pdfplumber.open(pdf_path)
            except Exception as e:
                print(f"pdfplumber open notice: {e}")

            for page_idx in range(len(doc)):
                page_num = page_idx + 1
                page = doc[page_idx]

                # 1. Tier 1: PyMuPDF Text
                extracted_text = page.get_text("text").strip()

                # 2. Tier 2: PyMuPDF Blocks (if standard text is short)
                if len(extracted_text) < 20:
                    try:
                        blocks = page.get_text("blocks")
                        block_lines = [b[4].strip() for b in blocks if len(b) >= 5 and b[4].strip()]
                        if block_lines:
                            extracted_text = "\n".join(block_lines)
                    except Exception as e:
                        print(f"PyMuPDF blocks extraction notice: {e}")

                # 3. Tier 3: pdfplumber Layout Extraction
                if len(extracted_text) < 20 and plumber_doc and page_idx < len(plumber_doc.pages):
                    try:
                        plumber_page = plumber_doc.pages[page_idx]
                        p_text = plumber_page.extract_text(layout=True) or plumber_page.extract_text() or ""
                        if len(p_text.strip()) > len(extracted_text):
                            extracted_text = p_text.strip()
                    except Exception as e:
                        print(f"pdfplumber page {page_num} extraction notice: {e}")

                # 4. Render thumbnail image (150 DPI)
                pix = page.get_pixmap(dpi=150)
                thumbnail_filename = f"page_{page_num}.png"
                thumbnail_path = os.path.join(output_dir, thumbnail_filename)
                pix.save(thumbnail_path)

                # 5. Tier 4: Tesseract OCR on thumbnail if text is still empty (Scanned PDF)
                if len(extracted_text) < 20:
                    try:
                        pil_img = Image.open(thumbnail_path)
                        ocr_text = pytesseract.image_to_string(pil_img).strip()
                        if len(ocr_text) > 10:
                            extracted_text = ocr_text
                    except Exception as ocr_err:
                        print(f"OCR fallback notice for page {page_num}: {ocr_err}")

                # If still empty, construct structural fallback text representation
                if not extracted_text or len(extracted_text) < 5:
                    extracted_text = f"[Page {page_num} Content Summary]: Document Page {page_num} contains visual diagrams, charts, or image specifications."

                # Normalize web path
                web_thumbnail_path = thumbnail_path.replace("\\", "/")

                pages_data.append({
                    "page_number": page_num,
                    "text_content": extracted_text,
                    "thumbnail_path": web_thumbnail_path
                })

            doc.close()
            if plumber_doc:
                plumber_doc.close()

        except Exception as e:
            print(f"Error processing PDF {pdf_path}: {e}")
            raise RuntimeError(f"Failed to process PDF: {str(e)}")

        return pages_data

pdf_service = PDFProcessingService()
