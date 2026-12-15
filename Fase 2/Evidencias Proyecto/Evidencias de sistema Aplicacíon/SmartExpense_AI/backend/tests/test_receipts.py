from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Receipt, User
from app.routers.receipts import delete_receipt, download_original, receipt_summary, update_receipt
from app.schemas import ReceiptUpdate


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_summary_groups_spending_by_month_and_category(db_session):
    user = User(email="user@example.com", name="Test User", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    db_session.add_all([
        Receipt(
            user_id=user.id,
            original_filename="one.png",
            original_path="one.png",
            total=Decimal("125.50"),
            category="Alimentación",
            issued_on=date.today(),
            created_at=datetime.now(),
        ),
        Receipt(
            user_id=user.id,
            original_filename="two.png",
            original_path="two.png",
            total=Decimal("80"),
            category="Transporte",
            issued_on=date.today(),
            created_at=datetime.now(),
        ),
    ])
    db_session.commit()

    summary = receipt_summary(user, db_session)

    assert summary["total"] == 205.5
    assert summary["receipt_count"] == 2
    assert summary["months"][-1] == {
        "month": date.today().strftime("%Y-%m"),
        "total": 205.5,
    }
    assert [item["category"] for item in summary["categories"]] == ["Alimentación", "Transporte"]


def test_update_expense_fields_and_archive_original_cannot_be_deleted(db_session, tmp_path):
    user = User(email="user@example.com", name="Test User", password_hash="hash")
    original = tmp_path / "receipt.pdf"
    original_bytes = b"%PDF-1.7 original archive"
    original.write_bytes(original_bytes)
    db_session.add(user)
    db_session.flush()
    receipt = Receipt(
        user_id=user.id,
        original_filename="receipt.pdf",
        original_path=str(original),
        total=Decimal("100"),
        category="Sin categoría",
    )
    db_session.add(receipt)
    db_session.commit()

    updated = update_receipt(
        receipt.id,
        ReceiptUpdate(merchant="  Mercado  ", total=Decimal("125.25"), category="Compras"),
        user,
        db_session,
    )

    assert updated.merchant == "Mercado"
    assert updated.total == 125.25
    assert updated.category == "Compras"
    original_response = download_original(receipt.id, user, db_session)
    assert original_response.path.read_bytes() == original_bytes
    assert original_response.filename == "receipt.pdf"
    with pytest.raises(HTTPException) as error:
        delete_receipt(receipt.id, user, db_session)
    assert error.value.status_code == 409
    assert original.read_bytes() == original_bytes
    assert db_session.get(Receipt, receipt.id) is not None
