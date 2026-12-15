from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class RestorationResult:
    restored: np.ndarray
    mask: np.ndarray
    damage_score: float
    notes: list[str]


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return image


def estimate_blur(gray: np.ndarray) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def build_damage_mask(gray: np.ndarray) -> tuple[np.ndarray, list[str]]:
    notes: list[str] = []
    h, w = gray.shape
    blur = cv2.GaussianBlur(gray, (5, 5), 0)

    # A black-hat emphasizes dark spots relative to their surroundings, rather
    # than marking every dark printed character as damage.
    kernel_size = min(41, max(15, (min(h, w) // 20) | 1))
    dark_kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (kernel_size, kernel_size)
    )
    dark_response = cv2.morphologyEx(blur, cv2.MORPH_BLACKHAT, dark_kernel)
    dark = cv2.threshold(dark_response, 35, 255, cv2.THRESH_BINARY)[1]
    dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))

    labels_count, labels, stats, _ = cv2.connectedComponentsWithStats(dark)
    dark_regions = np.zeros_like(gray)
    min_area = max(25, int(gray.size * 0.0002))
    for label in range(1, labels_count):
        x, y, component_w, component_h, area = stats[label]
        aspect_ratio = max(component_w / component_h, component_h / component_w)
        if area >= min_area and aspect_ratio <= 4:
            component = labels[y : y + component_h, x : x + component_w] == label
            region = dark_regions[y : y + component_h, x : x + component_w]
            region[component] = 255

    # Ignore ordinary white paper; only retain small, isolated clipped regions.
    bright = cv2.threshold(blur, 252, 255, cv2.THRESH_BINARY)[1]
    labels_count, labels, stats, _ = cv2.connectedComponentsWithStats(bright)
    bright_regions = np.zeros_like(gray)
    max_bright_area = int(gray.size * 0.02)
    for label in range(1, labels_count):
        x, y, component_w, component_h, area = stats[label]
        touches_edge = x == 0 or y == 0 or x + component_w == w or y + component_h == h
        if not touches_edge and area <= max_bright_area:
            component = labels[y : y + component_h, x : x + component_w] == label
            region = bright_regions[y : y + component_h, x : x + component_w]
            region[component] = 255

    # Bordes rotos / arrugas (gradiente alto anómalo en bloques)
    mag = cv2.Sobel(blur, cv2.CV_32F, 1, 1, ksize=3)
    mag = cv2.convertScaleAbs(mag)
    wrinkles = cv2.threshold(mag, 90, 255, cv2.THRESH_BINARY)[1]
    wrinkles = cv2.dilate(wrinkles, np.ones((2, 2), np.uint8), iterations=1)
    printed_ink = cv2.threshold(blur, 100, 255, cv2.THRESH_BINARY_INV)[1]
    printed_ink = cv2.dilate(printed_ink, np.ones((7, 7), np.uint8), iterations=1)
    wrinkles = cv2.bitwise_and(wrinkles, cv2.bitwise_not(printed_ink))

    mask = cv2.bitwise_or(dark_regions, bright_regions)
    mask = cv2.bitwise_or(mask, wrinkles)

    # Recortes en márgenes (papel rasgado)
    border = np.zeros_like(gray)
    edge = 8
    for region in (gray[:edge, :], gray[-edge:, :], gray[:, :edge], gray[:, -edge:]):
        if region.size and float(region.mean()) < 40:
            notes.append("margen rasgado o sombreado")
            break
    if float(gray[:edge, :].mean()) < 45:
        border[:edge, :] = 255
    if float(gray[-edge:, :].mean()) < 45:
        border[-edge:, :] = 255
    mask = cv2.bitwise_or(mask, border)

    coverage = float(np.count_nonzero(mask)) / float(mask.size)
    if coverage > 0.35:
        mask = cv2.erode(mask, np.ones((3, 3), np.uint8), iterations=1)
        notes.append("máscara recortada para no borrar texto válido")
    if coverage > 0.02:
        notes.append("se detectaron manchas, brillos o arrugas")
    blur_var = estimate_blur(gray)
    if blur_var < 80:
        notes.append("imagen borrosa: se aplica nitidez previa a OCR")
    return mask, notes


def _deskew_angle(gray: np.ndarray) -> float:
    coords = np.column_stack(np.where(gray < 200))
    if len(coords) < 50:
        return 0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 0.4 or abs(angle) > 20:
        return 0
    return angle


def deskew(
    gray: np.ndarray,
    angle: float | None = None,
    interpolation: int = cv2.INTER_CUBIC,
    border_value: int = 255,
) -> np.ndarray:
    if angle is None:
        angle = _deskew_angle(gray)
    if angle == 0:
        return gray
    h, w = gray.shape
    matrix = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(
        gray, matrix, (w, h), flags=interpolation, borderValue=border_value
    )


def restore_image(image: np.ndarray) -> RestorationResult:
    gray = _to_gray(image)
    gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    mask, notes = build_damage_mask(gray)
    restored = gray.copy()
    if np.count_nonzero(mask) > 20:
        restored = cv2.inpaint(gray, mask, 3, cv2.INPAINT_TELEA)
        notes.append("inpaint Telea sobre píxeles dañados")
    angle = _deskew_angle(restored)
    restored = deskew(restored, angle)
    aligned_mask = deskew(
        mask, angle, interpolation=cv2.INTER_NEAREST, border_value=0
    )
    blur_var = estimate_blur(restored)
    if blur_var < 90:
        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
        restored = cv2.filter2D(restored, -1, kernel)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    restored = clahe.apply(restored)
    binary = cv2.adaptiveThreshold(
        restored, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 12
    )
    damage_score = round(min(1.0, float(np.count_nonzero(mask)) / (mask.size * 0.25)), 3)
    color = cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)
    mask_view = cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)
    highlight = np.zeros_like(mask_view)
    highlight[:] = (40, 70, 235)
    blended = cv2.addWeighted(mask_view, 0.45, highlight, 0.55, 0)
    marked = cv2.dilate(aligned_mask, np.ones((3, 3), np.uint8)) > 0
    mask_view[marked] = blended[marked]
    return RestorationResult(restored=color, mask=mask_view, damage_score=damage_score, notes=notes)
