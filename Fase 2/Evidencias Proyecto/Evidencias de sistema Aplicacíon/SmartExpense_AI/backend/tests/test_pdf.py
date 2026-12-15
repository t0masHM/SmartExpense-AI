from pathlib import Path

import pytest

pytest.importorskip("reportlab")

from PIL import Image

from app.services.pdf_builder import build_pdf


def _pdf(tmp_path: Path, **kwargs) -> bytes:
    restored = tmp_path / "restored.png"
    Image.new("RGB", (240, 420), "white").save(restored)
    destination = tmp_path / "boleta.pdf"
    payload = {
        "restored_image_path": restored,
        "confidence": 0.84,
        "inferred_fields": ["total"],
        "merchant": "COMERCIAL ANDES SPA",
        "rut": "76.123.445-2",
        "folio": "004582",
        "total": 9320,
        "items": [{"description": "Cafe molido 250g", "amount": 4990}],
        "lines": [{"text": "TOTAL 9.320", "inferred": True}],
    }
    payload.update(kwargs)
    build_pdf(destination, **payload)
    return destination.read_bytes()


def test_pdf_preserves_restored_image_without_redrawing_ocr(tmp_path: Path):
    data = _pdf(tmp_path)
    assert data.startswith(b"%PDF")
    assert b"/Subtype /Image" in data
    assert b"SmartExpense" in data
    assert b"Nota de auditoria" in data
    assert b"COMERCIAL ANDES SPA" in data
    assert b"9.320*" not in data


def test_pdf_includes_inferred_fields_in_the_notes(tmp_path: Path):
    data = _pdf(tmp_path, inferred_fields=["rut", "total"])
    assert b"rut, total" in data
    assert b"Cafe molido" in data


def test_pdf_requires_a_restored_image(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        build_pdf(
            tmp_path / "boleta.pdf",
            restored_image_path=tmp_path / "missing.png",
            confidence=0.2,
            inferred_fields=[],
        )
