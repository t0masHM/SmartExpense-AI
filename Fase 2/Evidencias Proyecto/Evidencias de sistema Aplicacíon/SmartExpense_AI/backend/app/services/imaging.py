from pathlib import Path

import cv2
import fitz
import numpy as np


def read_image(path: str | Path) -> np.ndarray:
    source = Path(path)
    raw = source.read_bytes()
    if source.suffix.lower() == ".pdf":
        with fitz.open(stream=raw, filetype="pdf") as document:
            if not document.page_count:
                raise ValueError("El PDF no contiene páginas")
            page = document.load_page(0)
            scale = min(2.0, 1600 / max(page.rect.width, page.rect.height))
            raw = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes("png")
    encoded = np.frombuffer(raw, dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("No se pudo leer el archivo. Use JPG, PNG, WEBP o PDF.")
    return image


def write_image(path: str | Path, image: np.ndarray) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    extension = destination.suffix or ".png"
    ok, encoded = cv2.imencode(extension, image)
    if not ok:
        raise RuntimeError("No se pudo guardar la imagen restaurada")
    destination.write_bytes(encoded.tobytes())


def _odd(value: int, low: int, high: int) -> int:
    size = max(low, min(high, value))
    if size % 2 == 0:
        size -= 1
    return max(3, size)


def _limit_size(image: np.ndarray, max_side: int = 1600) -> np.ndarray:
    height, width = image.shape[:2]
    largest = max(height, width)
    if largest <= max_side:
        return image
    scale = max_side / largest
    return cv2.resize(image, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)


def _deskew(image: np.ndarray) -> tuple[np.ndarray, float]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    ink = (gray < 180).astype(np.uint8)
    coords = np.column_stack(np.where(ink > 0))[:, ::-1]
    if len(coords) < 80:
        return image, 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = 90 + angle
    elif angle > 45:
        angle -= 90
    if abs(angle) < 0.4 or abs(angle) > 12:
        return image, 0.0
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    rotated = cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return rotated, float(angle)


def _component_mask(binary: np.ndarray, min_area: int, max_area: int) -> np.ndarray:
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
    cleaned = np.zeros(binary.shape, dtype=np.uint8)
    for index in range(1, count):
        area = int(stats[index, cv2.CC_STAT_AREA])
        if min_area <= area <= max_area:
            cleaned[labels == index] = 255
    return cleaned


def _damage_mask(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    if min(height, width) < 32:
        return np.zeros((height, width), dtype=np.uint8)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    kernel = _odd(min(height, width) // 18, 15, 31)
    if kernel >= min(height, width):
        kernel = _odd(min(height, width) - 1, 3, 21)
    local = cv2.medianBlur(gray, kernel)

    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    stain = ((saturation > 28) & (value < 210) & (value > 25)).astype(np.uint8) * 255
    stain = cv2.morphologyEx(stain, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    tear = ((gray > 242) & (local < 225)).astype(np.uint8) * 255
    crease = ((gray + 35 < local) & (gray < 90)).astype(np.uint8) * 255
    crease = cv2.morphologyEx(crease, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 1)))

    page_area = height * width
    mask = np.maximum(stain, np.maximum(tear, crease))
    block = 35 if min(height, width) > 40 else 11
    text = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, 12)
    mask = cv2.bitwise_and(mask, cv2.bitwise_not(text))
    mask = _component_mask(mask, min_area=40, max_area=int(page_area * 0.18))
    if mask.any():
        mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=1)
    return mask


def find_rules(gray: np.ndarray) -> list[int]:
    ink = (gray < 150).astype(np.uint8) * 255
    width = gray.shape[1]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, width // 7), 1))
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel)
    row_sum = (horizontal > 0).sum(axis=1)
    rules: list[int] = []
    for y, total in enumerate(row_sum):
        if total > width * 0.32 and (not rules or y - rules[-1] > 5):
            rules.append(int(y))
    return rules


def restore_document(image: np.ndarray) -> dict:
    color = _limit_size(image)
    color, angle = _deskew(color)
    mask = _damage_mask(color)

    lab = cv2.cvtColor(color, cv2.COLOR_BGR2LAB)
    lightness, green_red, blue_yellow = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    lightness = clahe.apply(lightness)
    enhanced = cv2.cvtColor(cv2.merge((lightness, green_red, blue_yellow)), cv2.COLOR_LAB2BGR)
    restored = cv2.inpaint(enhanced, mask, 3, cv2.INPAINT_TELEA) if mask.any() else enhanced

    gray = cv2.cvtColor(restored, cv2.COLOR_BGR2GRAY)
    ocr_gray = clahe.apply(gray)
    damage_ratio = float((mask > 0).mean())
    return {
        "restored": restored,
        "ocr_gray": ocr_gray,
        "mask": mask,
        "damage_ratio": damage_ratio,
        "deskew": angle,
        "rules": find_rules(ocr_gray),
        "size": (restored.shape[1], restored.shape[0]),
    }
