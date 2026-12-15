from pathlib import Path

import numpy as np

GLYPHS = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["01110", "10001", "00001", "00110", "00001", "10001", "01110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
}


def resize_nn(image: np.ndarray, height: int = 16, width: int = 16) -> np.ndarray:
    if image.size == 0:
        return np.zeros((height, width), dtype=np.float32)
    ys = np.linspace(0, image.shape[0] - 1, height).astype(int)
    xs = np.linspace(0, image.shape[1] - 1, width).astype(int)
    return image[ys][:, xs].astype(np.float32)


def center_ink(image: np.ndarray, size: int = 16) -> np.ndarray:
    """Normaliza escala y posición para que el clasificador vea la forma, no el encuadre."""
    values = image.astype(np.float32)
    if values.size == 0:
        return np.zeros((size, size), dtype=np.float32)
    if values.max() > 1:
        values = values / 255.0
    mask = values > 0.45
    canvas = np.zeros((size, size), dtype=np.float32)
    if not mask.any():
        return canvas
    ys, xs = np.where(mask)
    crop = values[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    target = size - 4
    scale = target / max(crop.shape)
    resized = resize_nn(crop, max(1, int(round(crop.shape[0] * scale))), max(1, int(round(crop.shape[1] * scale))))
    y0 = (size - resized.shape[0]) // 2
    x0 = (size - resized.shape[1]) // 2
    canvas[y0 : y0 + resized.shape[0], x0 : x0 + resized.shape[1]] = resized
    return canvas


def _glyph(digit: int, ox: int, oy: int, scale: int = 2) -> np.ndarray:
    canvas = np.zeros((16, 16), dtype=np.float32)
    rows = GLYPHS[str(digit)]
    for y, row in enumerate(rows):
        for x, bit in enumerate(row):
            if bit != "1":
                continue
            y0, x0 = oy + y * scale, ox + x * scale
            y1, x1 = min(16, y0 + scale), min(16, x0 + scale)
            if y0 < 16 and x0 < 16:
                canvas[max(0, y0) : y1, max(0, x0) : x1] = 1.0
    return canvas


def _augment(image: np.ndarray, rng: np.random.Generator, occlude: bool) -> np.ndarray:
    damaged = image.copy()
    if occlude and rng.random() < 0.8:
        if rng.random() < 0.5:
            y = int(rng.integers(0, 16))
            damaged[y : y + 1, :] *= 0.15
        else:
            x = int(rng.integers(0, 16))
            damaged[:, x : x + 1] *= 0.15
        ink = np.argwhere(damaged > 0.5)
        if len(ink) > 4:
            drop = ink[rng.choice(len(ink), size=max(1, len(ink) // 6), replace=False)]
            damaged[drop[:, 0], drop[:, 1]] = 0
    centered = center_ink(damaged)
    noise = rng.random(centered.shape) < 0.015
    centered[noise] = np.clip(centered[noise] + rng.choice([0.0, 1.0], size=int(noise.sum())), 0, 1)
    return centered


def build_dataset(per_class: int, seed: int, occlude: bool = True) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    images = []
    labels = []
    for digit in range(10):
        for _ in range(per_class):
            ox = int(rng.integers(0, 5))
            oy = int(rng.integers(0, 4))
            images.append(_augment(_glyph(digit, ox, oy), rng, occlude).reshape(-1))
            labels.append(digit)
    return np.vstack(images).astype(np.float32), np.array(labels, dtype=np.int64)


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


def fit(features: np.ndarray, labels: np.ndarray, seed: int = 0, epochs: int = 80, lr: float = 0.6) -> dict:
    """Regresión logística multinomial. Clasifica dígitos con oclusión sintética."""
    rng = np.random.default_rng(seed)
    data = features.astype(np.float64)
    count, dim = data.shape
    weights = rng.normal(0, 0.01, size=(dim, 10))
    bias = np.zeros(10)
    target = np.eye(10)[labels]
    for _ in range(epochs):
        probs = _softmax(data @ weights + bias)
        grad = (probs - target) / count
        weights -= lr * (data.T @ grad + 1e-4 * weights)
        bias -= lr * grad.sum(axis=0)
    return {"W": weights.astype(np.float32), "b": bias.astype(np.float32)}


def predict(model: dict, features: np.ndarray) -> np.ndarray:
    probs = _softmax(features @ model["W"] + model["b"])
    return probs.argmax(axis=1)


def predict_digit(model: dict, image: np.ndarray) -> tuple[int, float]:
    prepared = center_ink(image)
    probs = _softmax((prepared.reshape(1, -1) @ model["W"]) + model["b"])[0]
    digit = int(probs.argmax())
    return digit, float(probs[digit])


def save_model(path: str | Path, model: dict) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    np.savez(destination, W=model["W"], b=model["b"])


def load_model(path: str | Path) -> dict:
    stored = np.load(path)
    return {"W": stored["W"], "b": stored["b"]}


def load_or_train(path: str | Path) -> dict:
    destination = Path(path)
    if destination.exists():
        try:
            return load_model(destination)
        except Exception:
            pass
    features, labels = build_dataset(160, seed=7, occlude=True)
    model = fit(features, labels, seed=7)
    try:
        save_model(destination, model)
    except OSError:
        pass
    return model
