import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from app.services.boleta_parser import format_rut_body, rut_dv

FONT_DIRS = [
    Path("/usr/share/fonts/truetype/dejavu"),
    Path(r"C:\Windows\Fonts"),
]
FONT_FILES = {
    "DejaVuSans-Bold.ttf": ["DejaVuSans-Bold.ttf", "arialbd.ttf", "segoeuib.ttf"],
    "DejaVuSansMono.ttf": ["DejaVuSansMono.ttf", "consola.ttf", "cour.ttf"],
    "DejaVuSans.ttf": ["DejaVuSans.ttf", "arial.ttf", "segoeui.ttf"],
}


def _font(name: str, size: int) -> ImageFont.ImageFont:
    for filename in FONT_FILES.get(name, [name]):
        for folder in FONT_DIRS:
            path = folder / filename
            if path.exists():
                return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def render_sample_image() -> Image.Image:
    body = "76123445"
    rut = f"{format_rut_body(body)}-{rut_dv(body)}"
    width, height = 640, 1040
    image = Image.new("RGB", (width, height), (252, 250, 246))
    draw = ImageDraw.Draw(image)
    title = _font("DejaVuSans-Bold.ttf", 28)
    strong = _font("DejaVuSans-Bold.ttf", 20)
    body_font = _font("DejaVuSansMono.ttf", 20)
    small = _font("DejaVuSans.ttf", 16)

    def center(text: str, y: int, font) -> None:
        box = draw.textbbox((0, 0), text, font=font)
        draw.text(((width - (box[2] - box[0])) / 2, y), text, fill=(20, 20, 20), font=font)

    def row(y: int, left: str, right: str, font=body_font) -> None:
        draw.text((36, y), left, fill=(20, 20, 20), font=font)
        box = draw.textbbox((0, 0), right, font=font)
        draw.text((width - 36 - (box[2] - box[0]), y), right, fill=(20, 20, 20), font=font)

    center("BOLETA ELECTRONICA", 36, title)
    center("COMERCIAL ANDES SPA", 78, strong)
    center("Av. Providencia 1234, Santiago", 112, small)
    center("Giro: minimarket", 136, small)
    draw.line((36, 172, width - 36, 172), fill=(30, 30, 30), width=2)
    row(196, f"RUT: {rut}", "FOLIO 004582", small)
    row(230, "FECHA: 03/10/2026", "HORA 14:22", small)
    draw.line((36, 270, width - 36, 270), fill=(30, 30, 30), width=2)
    row(300, "Cafe molido 250g", "4.990")
    row(344, "Azucar 1kg", "1.290")
    row(388, "Pan integral", "1.890")
    row(432, "Leche entera 1L", "1.150")
    draw.line((36, 490, width - 36, 490), fill=(30, 30, 30), width=2)
    row(530, "NETO", "7.832", strong)
    row(574, "IVA 19%", "1.488", strong)
    row(630, "TOTAL", "9.320", title)
    center("Gracias por su compra", 720, small)
    center("Documento de ejemplo para SmartExpense AI", 752, small)

    stain = Image.new("RGBA", image.size, (0, 0, 0, 0))
    stain_draw = ImageDraw.Draw(stain)
    stain_draw.ellipse((70, 500, 360, 760), fill=(110, 62, 28, 78))
    stain_draw.line((48, 400, 590, 418), fill=(255, 255, 255, 210), width=4)
    stain_draw.line((250, 575, 600, 560), fill=(32, 24, 18, 150), width=7)
    image = Image.alpha_composite(image.convert("RGBA"), stain).convert("RGB")
    image = ImageEnhance.Contrast(image).enhance(0.92)
    image = image.filter(ImageFilter.GaussianBlur(radius=0.6))
    return image.rotate(1.1, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(236, 232, 226))


def render_sample_bytes() -> bytes:
    buffer = io.BytesIO()
    render_sample_image().save(buffer, format="PNG")
    return buffer.getvalue()
