import os
import re
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ExportedResume, Resume, User
from ..schemas import ExportPDFRequest, ExportImageRequest, ExportHTMLRequest, ExportedResumeOut
from ..auth import get_current_user, get_user_from_token, security
from ..export_service import generate_pdf_from_html, generate_image_from_html, generate_html_file
from ..services.subscription import enforce_export_limit, increment_export_usage, require_export_quota

router = APIRouter(prefix="/api/exports", tags=["Exports"])


def build_download_filename(resume_name: Optional[str], file_type: Optional[str], fallback_file_name: Optional[str] = None) -> str:
    """
    Returns a clean, human-readable download filename using the exact editable name
    the user chose in the frontend (preserving spaces & readability), while keeping
    the UUID-suffixed file_name strictly for unique disk storage.
    """
    ext = (file_type or "pdf").strip().lower().lstrip(".")
    if ext not in ("pdf", "png", "html", "docx"):
        ext = "pdf"

    raw = (resume_name or "").strip()
    if not raw and fallback_file_name:
        raw = os.path.splitext(os.path.basename(fallback_file_name))[0]
    if not raw:
        raw = "Resume"

    # Strip illegal filesystem characters and control chars; preserve spaces & readable punctuation
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")

    # Avoid double extensions like "My Resume.pdf.pdf"
    if cleaned.lower().endswith(f".{ext}"):
        cleaned = cleaned[: -(len(ext) + 1)].strip(" .")

    if not cleaned:
        cleaned = "Resume"

    # Cap base length safely for Windows/macOS/Linux filesystems
    cleaned = cleaned[:120].strip(" .")
    return f"{cleaned}.{ext}"


def _serialize_export(export_record: ExportedResume) -> dict:
    return {
        "id": export_record.id,
        "resume_id": export_record.resume_id,
        "resume_name": export_record.resume_name,
        "file_type": export_record.file_type,
        "file_name": export_record.file_name,
        "download_name": build_download_filename(export_record.resume_name, export_record.file_type, export_record.file_name),
        "file_size": export_record.file_size,
        "target_job_title": export_record.target_job_title,
        "target_company": export_record.target_company,
        "template_name": export_record.template_name,
        "created_at": export_record.created_at,
    }


@router.post("/pdf", response_model=ExportedResumeOut, status_code=status.HTTP_201_CREATED)
async def export_pdf(
    payload: ExportPDFRequest,
    current_user: User = Depends(require_export_quota),
    db: Session = Depends(get_db)
):
    """
    Renders high-fidelity PDF from HTML, tracks it in the database for the user,
    and returns metadata for downloading.
    """
    if not payload.html or not payload.html.strip():
        raise HTTPException(status_code=400, detail="HTML content is required for PDF generation")

    enforce_export_limit(db, current_user)

    try:
        file_path, file_name, file_size = await generate_pdf_from_html(
            html_content=payload.html,
            base_filename=payload.name or "resume"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")

    target_job = None
    target_comp = None
    tmpl_name = None
    if payload.resume_id:
        r = db.query(Resume).filter(Resume.id == payload.resume_id, Resume.user_id == current_user.id).first()
        if r:
            target_job = r.target_job_title
            target_comp = r.target_company
            # Read font/style name from settings
            try:
                import json
                s = json.loads(r.settings_json) if isinstance(r.settings_json, str) else r.settings_json
                tmpl_name = s.get("bodyFont", "Standard").split(",")[0]
            except Exception:
                tmpl_name = "Custom"

    export_record = ExportedResume(
        user_id=current_user.id,
        resume_id=payload.resume_id,
        resume_name=payload.name or "Resume",
        file_type="pdf",
        file_name=file_name,
        file_path=file_path,
        file_size=file_size,
        target_job_title=target_job,
        target_company=target_comp,
        template_name=tmpl_name,
    )
    db.add(export_record)
    db.commit()
    db.refresh(export_record)

    increment_export_usage(db, current_user)

    return _serialize_export(export_record)


@router.post("/image", response_model=ExportedResumeOut, status_code=status.HTTP_201_CREATED)
async def export_image(
    payload: ExportImageRequest,
    current_user: User = Depends(require_export_quota),
    db: Session = Depends(get_db)
):
    """
    Renders high-resolution PNG image (Retina quality) from HTML and tracks it in the database.
    """
    if not payload.html or not payload.html.strip():
        raise HTTPException(status_code=400, detail="HTML content is required for image generation")

    enforce_export_limit(db, current_user)

    try:
        file_path, file_name, file_size = await generate_image_from_html(
            html_content=payload.html,
            base_filename=payload.name or "resume"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Image generation failed: {str(e)}")

    target_job = None
    target_comp = None
    tmpl_name = None
    if payload.resume_id:
        r = db.query(Resume).filter(Resume.id == payload.resume_id, Resume.user_id == current_user.id).first()
        if r:
            target_job = r.target_job_title
            target_comp = r.target_company
            try:
                import json
                s = json.loads(r.settings_json) if isinstance(r.settings_json, str) else r.settings_json
                tmpl_name = s.get("bodyFont", "Standard").split(",")[0]
            except Exception:
                tmpl_name = "Custom"

    export_record = ExportedResume(
        user_id=current_user.id,
        resume_id=payload.resume_id,
        resume_name=payload.name or "Resume",
        file_type="png",
        file_name=file_name,
        file_path=file_path,
        file_size=file_size,
        target_job_title=target_job,
        target_company=target_comp,
        template_name=tmpl_name,
    )
    db.add(export_record)
    db.commit()
    db.refresh(export_record)

    increment_export_usage(db, current_user)

    return _serialize_export(export_record)


@router.post("/html", response_model=ExportedResumeOut, status_code=status.HTTP_201_CREATED)
async def export_html(
    payload: ExportHTMLRequest,
    current_user: User = Depends(require_export_quota),
    db: Session = Depends(get_db)
):
    """
    Saves standalone HTML document and tracks it in the database.
    """
    if not payload.html or not payload.html.strip():
        raise HTTPException(status_code=400, detail="HTML content is required")

    enforce_export_limit(db, current_user)

    try:
        file_path, file_name, file_size = await generate_html_file(
            html_content=payload.html,
            base_filename=payload.name or "resume"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"HTML export failed: {str(e)}")

    target_job = None
    target_comp = None
    tmpl_name = None
    if payload.resume_id:
        r = db.query(Resume).filter(Resume.id == payload.resume_id, Resume.user_id == current_user.id).first()
        if r:
            target_job = r.target_job_title
            target_comp = r.target_company
            try:
                import json
                s = json.loads(r.settings_json) if isinstance(r.settings_json, str) else r.settings_json
                tmpl_name = s.get("bodyFont", "Standard").split(",")[0]
            except Exception:
                tmpl_name = "Custom"

    export_record = ExportedResume(
        user_id=current_user.id,
        resume_id=payload.resume_id,
        resume_name=payload.name or "Resume",
        file_type="html",
        file_name=file_name,
        file_path=file_path,
        file_size=file_size,
        target_job_title=target_job,
        target_company=target_comp,
        template_name=tmpl_name,
    )
    db.add(export_record)
    db.commit()
    db.refresh(export_record)

    increment_export_usage(db, current_user)

    return _serialize_export(export_record)


@router.get("", response_model=List[ExportedResumeOut])
def list_exports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lists all active exported files created by the logged-in user (excluding soft-deleted)."""
    exports = (
        db.query(ExportedResume)
        .filter(ExportedResume.user_id == current_user.id, ExportedResume.is_deleted == False)
        .order_by(ExportedResume.created_at.desc())
        .all()
    )
    return [_serialize_export(e) for e in exports]


@router.get("/download/{export_id}")
def download_export(
    export_id: int,
    token: Optional[str] = None,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
):
    """Downloads an exported file, ensuring the file belongs to the authenticated user."""
    user = None
    if credentials and credentials.credentials:
        user = get_user_from_token(credentials.credentials, db)
    elif token:
        user = get_user_from_token(token, db)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials or token expired",
            headers={"WWW-Authenticate": "Bearer"},
        )

    export = (
        db.query(ExportedResume)
        .filter(ExportedResume.id == export_id, ExportedResume.user_id == user.id, ExportedResume.is_deleted == False)
        .first()
    )
    if not export or not os.path.exists(export.file_path):
        raise HTTPException(status_code=404, detail="Exported file not found")

    if export.file_type == "pdf":
        media_type = "application/pdf"
    elif export.file_type == "png":
        media_type = "image/png"
    elif export.file_type == "html":
        media_type = "text/html; charset=utf-8"
    else:
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    download_filename = build_download_filename(export.resume_name, export.file_type, export.file_name)
    return FileResponse(
        path=export.file_path,
        filename=download_filename,
        media_type=media_type,
    )


@router.delete("/{export_id}", status_code=status.HTTP_200_OK)
def delete_export(
    export_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Soft-deletes an exported file entry, cleaning up disk while retaining lifetime quota metrics."""
    export = (
        db.query(ExportedResume)
        .filter(ExportedResume.id == export_id, ExportedResume.user_id == current_user.id, ExportedResume.is_deleted == False)
        .first()
    )
    if not export:
        raise HTTPException(status_code=404, detail="Export not found")

    if os.path.exists(export.file_path):
        try:
            os.remove(export.file_path)
        except Exception:
            pass

    export.is_deleted = True
    export.deleted_at = datetime.utcnow()
    db.commit()
    return {"message": "Export deleted successfully", "id": export_id}
