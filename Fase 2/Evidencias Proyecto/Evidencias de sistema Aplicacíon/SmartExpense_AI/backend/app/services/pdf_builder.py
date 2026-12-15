from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas


INK = HexColor("#1c1916")
MUTED = HexColor("#6e655d")
ACCENT = HexColor("#143f36")
PAPER = HexColor("#fbf7f1")
LINE = HexColor("#e5dcd2")
WARN = HexColor("#9a3412")


def _latin(text: str) -> str:
    return str(text).encode("latin-1", "replace").decode("latin-1")


def _money(value) -> str:
    if value is None or value == "":
        return "—"
    number = float(value)
    if abs(number - round(number)) < 0.001:
        return f"${int(round(number)):,}".replace(",", ".")
    return f"${number:,.2f}"


def _date(value) -> str:
    if value is None:
        return "—"
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    return str(value)


def _wrap(pdf: canvas.Canvas, text: str, x: float, y: float, width: float, font="Helvetica", size=9, leading=12, color=INK):
    pdf.setFillColor(color)
    pdf.setFont(font, size)
    lines = simpleSplit(_latin(text), font, size, width)
    for line in lines:
        if y < 48:
            pdf.showPage()
            y = A4[1] - 48
            pdf.setFillColor(color)
            pdf.setFont(font, size)
        pdf.drawString(x, y, line)
        y -= leading
    return y


def build_pdf(
    path: str | Path,
    *,
    restored_image_path: str | Path | None,
    confidence: float,
    inferred_fields: list[str],
    words: list[dict] | None = None,
    rules: list[int] | None = None,
    image_size: tuple[int, int] | None = None,
    merchant: str | None = None,
    rut: str | None = None,
    folio: str | None = None,
    issued_on=None,
    net=None,
    tax=None,
    total=None,
    items: list | None = None,
    lines: list | None = None,
) -> None:
    del words, rules, image_size
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image_path = Path(restored_image_path) if restored_image_path else None
    if image_path is None or not image_path.is_file():
        raise FileNotFoundError("No hay imagen restaurada para armar el PDF")

    page_w, page_h = A4
    margin = 36
    fields = ", ".join(inferred_fields) if inferred_fields else "ninguno"
    footer = _latin(
        f"SmartExpense AI  ·  confianza {confidence * 100:.0f}%  ·  "
        f"campos inferidos: {fields}. Apoyo de auditoria; no reemplaza el documento tributario."
    )

    pdf = canvas.Canvas(str(destination), pagesize=A4, pageCompression=0)
    pdf.setTitle("Boleta reconstruida")
    pdf.setAuthor("SmartExpense AI")
    pdf.setFillColor(PAPER)
    pdf.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    pdf.setStrokeColor(LINE)
    pdf.setLineWidth(0.8)
    pdf.roundRect(18, 18, page_w - 36, page_h - 36, 8, fill=0, stroke=1)

    footer_h = 46
    content_w = page_w - margin * 2
    content_h = page_h - margin - footer_h - 18
    pdf.drawImage(
        ImageReader(str(image_path)),
        margin,
        footer_h + 12,
        width=content_w,
        height=content_h,
        preserveAspectRatio=True,
        anchor="c",
        mask="auto",
    )
    pdf.setFillColor(MUTED)
    pdf.setFont("Helvetica", 7.2)
    for index, line in enumerate(simpleSplit(footer, "Helvetica", 7.2, content_w)):
        pdf.drawString(margin, 28 - index * 9, line)

    pdf.showPage()
    pdf.setFillColor(PAPER)
    pdf.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    y = page_h - 48
    pdf.setFillColor(ACCENT)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(margin, y, _latin("Nota de auditoria"))
    y -= 18
    y = _wrap(
        pdf,
        "La primera pagina conserva la imagen restaurada para no reescribir el OCR sobre el diseno original. "
        "Los campos de esta nota salen de la lectura automatica y deben contrastarse con el documento.",
        margin,
        y,
        content_w,
        size=9,
        leading=12,
        color=MUTED,
    )
    y -= 10

    pairs = [
        ("Comercio", merchant or "—"),
        ("RUT", rut or "—"),
        ("Folio", folio or "—"),
        ("Fecha", _date(issued_on)),
        ("Neto", _money(net)),
        ("IVA", _money(tax)),
        ("Total", _money(total)),
        ("Confianza", f"{confidence * 100:.0f}%"),
        ("Campos inferidos", fields),
    ]
    pdf.setStrokeColor(LINE)
    for label, value in pairs:
        pdf.setFillColor(MUTED)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(margin, y, _latin(label.upper()))
        pdf.setFillColor(WARN if label == "Campos inferidos" and inferred_fields else INK)
        pdf.setFont("Helvetica", 11)
        pdf.drawString(margin + 150, y, _latin(str(value))[:90])
        pdf.line(margin, y - 6, page_w - margin, y - 6)
        y -= 22
        if y < 80:
            pdf.showPage()
            y = page_h - 48

    y -= 8
    y = _wrap(pdf, "Items", margin, y, content_w, font="Helvetica-Bold", size=12, leading=16, color=ACCENT)
    if items:
        for item in items:
            description = item.get("description", "") if isinstance(item, dict) else str(item)
            amount = item.get("amount") if isinstance(item, dict) else None
            y = _wrap(pdf, f"• {description}  —  {_money(amount)}", margin, y, content_w, size=10, leading=14)
    else:
        y = _wrap(pdf, "No se reconocieron items en columnas.", margin, y, content_w, size=10, color=MUTED)

    y -= 10
    y = _wrap(pdf, "Lectura linea a linea", margin, y, content_w, font="Helvetica-Bold", size=12, leading=16, color=ACCENT)
    transcript = lines or []
    if not transcript:
        _wrap(pdf, "Sin texto leido.", margin, y, content_w, size=9, color=MUTED)
    else:
        for line in transcript[:80]:
            if isinstance(line, dict):
                text = line.get("text") or ""
                mark = " *" if line.get("inferred") else ""
            else:
                text, mark = str(line), ""
            y = _wrap(pdf, f"{text}{mark}", margin, y, content_w, size=8.5, leading=11, color=WARN if mark else INK)

    pdf.save()
