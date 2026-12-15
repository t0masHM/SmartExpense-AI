import asyncio
import logging
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.models import Receipt, User
from app.schemas import ReceiptOut, ReceiptUpdate
from app.services.pipeline import process_receipt
from app.services.sample_receipt import render_sample_bytes

logger = logging.getLogger(__name__)
router = APIRouter()
MAX_BYTES = 12 * 1024 * 1024


def sniff(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(data) > 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    return None


def money(value):
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def to_out(receipt: Receipt) -> ReceiptOut:
    payload = ReceiptOut.model_validate(receipt)
    email = receipt.owner.email if receipt.owner else None
    return payload.model_copy(update={
        "owner_email": email,
        "original_is_pdf": Path(receipt.original_path).suffix.lower() == ".pdf",
    })


def owned(db: Session, user: User, receipt_id: int) -> Receipt:
    receipt = db.scalar(select(Receipt).options(joinedload(Receipt.owner)).where(Receipt.id == receipt_id))
    if receipt is None or (receipt.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Boleta no encontrada")
    return receipt


@router.get("/sample")
def sample_receipt(_user: User = Depends(get_current_user)):
    return Response(
        content=render_sample_bytes(),
        media_type="image/png",
        headers={"Content-Disposition": "inline; filename=boleta-danada-ejemplo.png"},
    )


@router.get("", response_model=list[ReceiptOut])
def list_receipts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = select(Receipt).options(joinedload(Receipt.owner)).order_by(Receipt.created_at.desc()).limit(200)
    if user.role != "admin":
        query = query.where(Receipt.user_id == user.id)
    rows = db.scalars(query).unique().all()
    return [to_out(row) for row in rows]


@router.get("/summary")
def receipt_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = select(Receipt)
    if user.role != "admin":
        query = query.where(Receipt.user_id == user.id)
    receipts = db.scalars(query).all()

    today = date.today()
    month_starts = []
    year, month = today.year, today.month
    for _ in range(6):
        month_starts.append(date(year, month, 1))
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    month_starts.reverse()
    monthly_totals = {item.isoformat()[:7]: Decimal("0") for item in month_starts}
    category_totals: dict[str, Decimal] = {}
    total_spent = Decimal("0")
    total_count = 0

    for receipt in receipts:
        if receipt.total is None:
            continue
        amount = Decimal(str(receipt.total))
        total_spent += amount
        total_count += 1
        stamp = receipt.issued_on or (receipt.created_at.date() if receipt.created_at else None)
        if stamp:
            month_key = stamp.strftime("%Y-%m")
            if month_key in monthly_totals:
                monthly_totals[month_key] += amount
        category = receipt.category or "Sin categoría"
        category_totals[category] = category_totals.get(category, Decimal("0")) + amount

    categories = [
        {"category": category, "total": float(amount)}
        for category, amount in sorted(category_totals.items(), key=lambda item: item[1], reverse=True)
    ]
    months = [
        {"month": month_key, "total": float(amount)}
        for month_key, amount in monthly_totals.items()
    ]
    return {
        "total": float(total_spent),
        "receipt_count": total_count,
        "months": months,
        "categories": categories,
    }


@router.post("", response_model=ReceiptOut, status_code=201)
async def create_receipt(
    file: UploadFile = File(...),
    category: str = Form(default="Sin categoría", min_length=1, max_length=80),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el máximo de 12 MB")
    kind = sniff(raw)
    if kind is None:
        raise HTTPException(status_code=400, detail="Formato no admitido. Use JPG, PNG, WEBP o PDF")

    work_id = uuid.uuid4().hex
    folder = Path(settings.upload_dir)
    folder.mkdir(parents=True, exist_ok=True)
    extension = ".jpg" if kind == "jpg" else f".{kind}"
    original_path = folder / f"{work_id}{extension}"
    original_path.write_bytes(raw)
    filename = Path(file.filename or "boleta").name[:180] or "boleta"

    receipt = Receipt(
        user_id=user.id,
        original_filename=filename,
        original_path=str(original_path),
        category=category.strip() or "Sin categoría",
        status="processed",
    )
    try:
        result = await asyncio.to_thread(
            process_receipt,
            str(original_path),
            work_id,
            settings.upload_dir,
            settings.model_path,
        )
        receipt.restored_path = result["restored_path"]
        receipt.pdf_path = result["pdf_path"]
        receipt.merchant = result["merchant"]
        receipt.rut = result["rut"]
        receipt.folio = result["folio"]
        receipt.issued_on = result["issued_on"]
        receipt.net = money(result["net"])
        receipt.tax = money(result["tax"])
        receipt.total = money(result["total"])
        receipt.items = result["items"]
        receipt.lines = result["lines"]
        receipt.inferred_fields = result["inferred_fields"]
        receipt.confidence = result["confidence"]
        receipt.damage_ratio = result["damage_ratio"]
    except Exception:
        logger.exception("Fallo al reconstruir %s", filename)
        receipt.status = "error"
        receipt.error = "No se pudo leer la boleta. Revise que el archivo esté completo y legible."
    db.add(receipt)
    db.commit()
    db.refresh(receipt)
    receipt.owner = user
    return to_out(receipt)


@router.patch("/{receipt_id}", response_model=ReceiptOut)
def update_receipt(
    receipt_id: int,
    updates: ReceiptUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    receipt = owned(db, user, receipt_id)
    for field, value in updates.model_dump(exclude_unset=True).items():
        setattr(receipt, field, value)
    db.commit()
    db.refresh(receipt)
    receipt.owner = user if receipt.user_id == user.id else receipt.owner
    return to_out(receipt)


@router.get("/{receipt_id}", response_model=ReceiptOut)
def get_receipt(receipt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return to_out(owned(db, user, receipt_id))


@router.get("/{receipt_id}/original")
def download_original(receipt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    receipt = owned(db, user, receipt_id)
    path = Path(receipt.original_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="El archivo original no está disponible")
    media_type = "application/pdf" if path.suffix.lower() == ".pdf" else None
    filename = receipt.original_filename
    if Path(filename).suffix.lower() != path.suffix.lower():
        filename = f"{Path(filename).stem}{path.suffix}"
    return FileResponse(path, media_type=media_type, filename=filename)


@router.get("/{receipt_id}/image")
def receipt_image(receipt_id: int, kind: str = "restored", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    receipt = owned(db, user, receipt_id)
    path = receipt.original_path if kind == "original" else receipt.restored_path
    if kind not in {"original", "restored"} or not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="Imagen no disponible")
    return FileResponse(path)


@router.get("/{receipt_id}/pdf")
def receipt_pdf(receipt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    receipt = owned(db, user, receipt_id)
    if not receipt.pdf_path or not Path(receipt.pdf_path).exists():
        raise HTTPException(status_code=404, detail="El PDF todavía no está disponible")
    filename = f"boleta_{receipt.id}.pdf"
    return FileResponse(receipt.pdf_path, media_type="application/pdf", filename=filename)


@router.delete("/{receipt_id}")
def delete_receipt(receipt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned(db, user, receipt_id)
    raise HTTPException(status_code=409, detail="Las boletas archivadas y sus originales se conservan para auditoría")
