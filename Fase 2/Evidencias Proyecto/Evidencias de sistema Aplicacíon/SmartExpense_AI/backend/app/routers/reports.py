from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_user
from app.database import get_db
from app.models import Receipt, User
from app.services.excel_report import build_workbook

router = APIRouter()


@router.get("/excel")
def download_excel(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="La fecha inicial es posterior a la final")
    query = select(Receipt).options(joinedload(Receipt.owner)).order_by(Receipt.created_at.desc())
    if user.role != "admin":
        query = query.where(Receipt.user_id == user.id)
    rows = db.scalars(query).unique().all()
    selected = []
    for receipt in rows:
        stamp = receipt.issued_on or (receipt.created_at.date() if receipt.created_at else None)
        if date_from or date_to:
            if stamp is None:
                continue
            if date_from and stamp < date_from:
                continue
            if date_to and stamp > date_to:
                continue
        selected.append(receipt)
    content = build_workbook(selected)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=auditoria_smartexpense.xlsx"},
    )
