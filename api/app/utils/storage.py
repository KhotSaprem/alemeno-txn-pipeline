import os
import uuid

from fastapi import HTTPException, UploadFile

from app.config import settings


async def save_upload(file: UploadFile) -> str:
    """Validate extension + size, persist to UPLOAD_DIR, return path."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted.")

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    contents = await file.read()
    if len(contents) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    dest = os.path.join(settings.UPLOAD_DIR, f"{uuid.uuid4()}.csv")
    with open(dest, "wb") as f:
        f.write(contents)

    return dest
