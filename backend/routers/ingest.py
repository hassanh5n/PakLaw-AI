from anyio import to_thread
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.auth import require_roles
from backend.config import DATA_ROOT, INDEX_ROOT
from backend.models.schemas import IngestResponse
from core.access_control import UserRecord
from core.ingest_private import MAX_PDF_BYTES, store_uploads
from core.firm_paths import pdf_name

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/firm", response_model=IngestResponse)
async def ingest_firm(
    file: UploadFile = File(...),
    firm_id: str | None = Form(None),
    access_level: str = Form("firm"),
    user: UserRecord = Depends(require_roles("admin")),
) -> IngestResponse:
    if not user.firm_id or (firm_id is not None and firm_id != user.firm_id):
        raise HTTPException(403, "Uploads are limited to your firm.")
    if access_level not in {"firm", "admin"}:
        raise HTTPException(422, "Invalid document access level.")
    contents = await file.read(MAX_PDF_BYTES + 1)
    if len(contents) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF exceeds 25 MiB.")
    try:
        filename = pdf_name(file.filename)
        await to_thread.run_sync(store_uploads, [(filename, contents)], user.firm_id,
                                 access_level, DATA_ROOT, INDEX_ROOT)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(503, "Upload failed. Check firm storage and model availability.") from exc
    return IngestResponse(ok=True, firm_id=user.firm_id, filename=filename,
                          message="PDF indexed and available for search.")
