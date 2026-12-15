from datetime import date, datetime
from io import BytesIO
from types import SimpleNamespace

from openpyxl import load_workbook

from app.services.excel_report import build_workbook


def test_excel_contains_summary_items_and_trace():
    receipt = SimpleNamespace(
        id=7,
        created_at=datetime(2026, 10, 3, 14, 22),
        owner=SimpleNamespace(email="demo@smartexpense.local"),
        original_filename="boleta.png",
        merchant="COMERCIAL ANDES SPA",
        rut="76.123.445-2",
        folio="004582",
        issued_on=date(2026, 10, 3),
        net=7832,
        tax=1488,
        total=9320,
        category="Alimentación",
        confidence=0.9,
        damage_ratio=0.12,
        inferred_fields=["items"],
        status="processed",
        items=[{"description": "Cafe molido 250g", "amount": 4990}],
        lines=[{"text": "TOTAL 9.320", "inferred": True}],
    )
    book = load_workbook(BytesIO(build_workbook([receipt])))
    assert book.sheetnames == ["Resumen", "Items", "Trazabilidad", "Notas"]
    assert book["Resumen"]["E2"].value == "COMERCIAL ANDES SPA"
    assert book["Resumen"]["K2"].value == 9320
    assert book["Resumen"]["L2"].value == "Alimentación"
    assert book["Items"]["C2"].value == "Cafe molido 250g"
    assert book["Trazabilidad"]["D2"].value == "sí"
    assert "No reemplaza" in book["Notas"]["A5"].value
