import os
import shutil
from pathlib import Path

import numpy as np
import pytesseract


def configure_tesseract() -> None:
    exe = shutil.which("tesseract")
    for candidate in (
        exe,
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if candidate and Path(candidate).exists():
            pytesseract.pytesseract.tesseract_cmd = candidate
            break
    prefixes = [
        os.environ.get("TESSDATA_PREFIX", ""),
        "/usr/share/tesseract-ocr/5/tessdata",
        "/usr/share/tesseract-ocr/4.00/tessdata",
        "/usr/share/tessdata",
        r"C:\Program Files\Tesseract-OCR\tessdata",
    ]
    for prefix in prefixes:
        if prefix and Path(prefix, "spa.traineddata").exists():
            os.environ["TESSDATA_PREFIX"] = prefix
            return


def extract_words(gray: np.ndarray) -> list[dict]:
    configure_tesseract()
    data = pytesseract.image_to_data(
        gray,
        output_type=pytesseract.Output.DICT,
        config="--oem 3 --psm 6 -l spa+eng",
    )
    words = []
    total = len(data["text"])
    for index in range(total):
        text = (data["text"][index] or "").strip()
        if not text:
            continue
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = -1
        if confidence < 0:
            continue
        words.append(
            {
                "text": text,
                "conf": confidence,
                "x": int(data["left"][index]),
                "y": int(data["top"][index]),
                "w": int(data["width"][index]),
                "h": int(data["height"][index]),
                "block": int(data["block_num"][index]),
                "par": int(data["par_num"][index]),
                "line": int(data["line_num"][index]),
                "inferred": False,
            }
        )
    return words


def group_lines(words: list[dict]) -> list[dict]:
    buckets: dict[tuple, list] = {}
    order: list[tuple] = []
    for word in words:
        key = (word["block"], word["par"], word["line"])
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(word)
    lines = []
    for key in order:
        row = sorted(buckets[key], key=lambda item: item["x"])
        lines.append(
            {
                "text": " ".join(item["text"] for item in row),
                "inferred": any(item["inferred"] for item in row),
                "words": row,
            }
        )
    return lines
