import numpy as np

from app.services.charfix import DIGIT_LIKE, digit_like_ratio, fix_numeric_token
from app.services.digit_model import predict_digit, resize_nn


def _overlaps_damage(word: dict, mask: np.ndarray) -> bool:
    height, width = mask.shape[:2]
    x0 = max(0, int(word["x"]))
    y0 = max(0, int(word["y"]))
    x1 = min(width, x0 + max(1, int(word["w"])))
    y1 = min(height, y0 + max(1, int(word["h"])))
    if x1 <= x0 or y1 <= y0:
        return False
    roi = mask[y0:y1, x0:x1]
    return bool(roi.size) and float((roi > 0).mean()) > 0.06


def _ink_image(crop: np.ndarray) -> np.ndarray | None:
    if crop.size < 12:
        return None
    ink = (crop < 165).astype(np.float32)
    if ink.mean() > 0.72:
        ink = 1.0 - ink
    if ink.mean() < 0.02:
        return None
    return resize_nn(ink)


def _mlp_refine(gray: np.ndarray, word: dict, text: str, model: dict) -> tuple[str, bool]:
    if len(text) < 1 or len(text) > 10 or word["w"] < 8 * max(1, len(text) // 2):
        return text, False
    height, width = gray.shape[:2]
    x0 = max(0, int(word["x"]))
    y0 = max(0, int(word["y"]))
    x1 = min(width, x0 + int(word["w"]))
    y1 = min(height, y0 + int(word["h"]))
    crop = gray[y0:y1, x0:x1]
    if crop.size == 0 or crop.shape[1] < len(text):
        return text, False
    chars = list(text)
    changed = False
    step = crop.shape[1] / len(chars)
    for index, char in enumerate(chars):
        if char not in DIGIT_LIKE or char in ".,- ":
            continue
        piece = crop[:, int(index * step) : max(int(index * step) + 1, int((index + 1) * step))]
        prepared = _ink_image(piece)
        if prepared is None:
            continue
        digit, probability = predict_digit(model, prepared)
        if probability >= 0.72 and str(digit) != char:
            chars[index] = str(digit)
            changed = True
    return "".join(chars), changed


def refine_words(gray: np.ndarray, mask: np.ndarray, words: list[dict], model: dict) -> list[dict]:
    refined = []
    for word in words:
        current = dict(word)
        text = current["text"]
        damaged = current["conf"] < 58 or _overlaps_damage(current, mask)
        if damaged and digit_like_ratio(text) >= 0.75:
            fixed, changed = fix_numeric_token(text)
            if changed:
                text = fixed
                current["inferred"] = True
            rebuilt, model_changed = _mlp_refine(gray, current, text, model)
            if model_changed:
                text = rebuilt
                current["inferred"] = True
        current["text"] = text
        refined.append(current)
    return refined
