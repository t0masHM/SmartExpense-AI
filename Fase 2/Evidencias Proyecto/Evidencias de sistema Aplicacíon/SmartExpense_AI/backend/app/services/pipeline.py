from pathlib import Path

from app.services.boleta_parser import parse_boleta
from app.services.digit_model import load_or_train
from app.services.imaging import read_image, restore_document, write_image
from app.services.infer import refine_words
from app.services.ocr_engine import extract_words, group_lines
from app.services.pdf_builder import build_pdf


def _confidence(words: list[dict], damage_ratio: float) -> float:
    if not words:
        return 0.0
    mean = sum(word["conf"] for word in words) / len(words) / 100
    inferred = sum(1 for word in words if word.get("inferred"))
    score = mean - min(0.35, damage_ratio * 1.6) - min(0.2, inferred * 0.03)
    return round(max(0.0, min(1.0, score)), 4)


def process_receipt(source_path: str, work_id: str, upload_dir: str, model_path: str) -> dict:
    folder = Path(upload_dir)
    folder.mkdir(parents=True, exist_ok=True)
    original = read_image(source_path)
    restored = restore_document(original)
    model = load_or_train(model_path)
    words = refine_words(restored["ocr_gray"], restored["mask"], extract_words(restored["ocr_gray"]), model)
    lines = group_lines(words)
    parsed = parse_boleta(lines)
    confidence = _confidence(words, restored["damage_ratio"])

    restored_path = folder / f"{work_id}_restaurada.png"
    pdf_path = folder / f"{work_id}.pdf"
    write_image(restored_path, restored["restored"])
    build_pdf(
        pdf_path,
        restored_image_path=str(restored_path),
        confidence=confidence,
        inferred_fields=parsed["inferred_fields"],
        merchant=parsed["merchant"],
        rut=parsed["rut"],
        folio=parsed["folio"],
        issued_on=parsed["issued_on"],
        net=parsed["net"],
        tax=parsed["tax"],
        total=parsed["total"],
        items=parsed["items"],
        lines=[{"text": line["text"], "inferred": line["inferred"]} for line in lines][:200],
    )
    return {
        "restored_path": str(restored_path),
        "pdf_path": str(pdf_path),
        "merchant": parsed["merchant"],
        "rut": parsed["rut"],
        "folio": parsed["folio"],
        "issued_on": parsed["issued_on"],
        "net": parsed["net"],
        "tax": parsed["tax"],
        "total": parsed["total"],
        "items": parsed["items"],
        "inferred_fields": parsed["inferred_fields"],
        "lines": [{"text": line["text"], "inferred": line["inferred"]} for line in lines][:200],
        "confidence": confidence,
        "damage_ratio": round(restored["damage_ratio"], 4),
        "word_count": len(words),
    }
