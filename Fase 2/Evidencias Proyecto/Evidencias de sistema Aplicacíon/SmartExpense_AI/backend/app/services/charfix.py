DIGIT_LIKE = set("0123456789OoIl|SsBbZzGg")
TRANSLATION = str.maketrans(
    {
        "O": "0",
        "o": "0",
        "I": "1",
        "l": "1",
        "|": "1",
        "S": "5",
        "s": "5",
        "B": "8",
        "b": "8",
        "Z": "2",
        "z": "2",
        "G": "6",
        "g": "6",
    }
)


def digit_like_ratio(text: str) -> float:
    chars = [char for char in text if char.isalnum()]
    if not chars:
        return 0.0
    return sum(char in DIGIT_LIKE for char in chars) / len(chars)


def fix_numeric_token(text: str) -> tuple[str, bool]:
    """Corrige confusiones típicas de OCR en tokens que son casi numéricos."""
    if digit_like_ratio(text) < 0.75:
        return text, False
    fixed = text.translate(TRANSLATION)
    return fixed, fixed != text
