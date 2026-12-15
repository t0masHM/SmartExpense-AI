import numpy as np

from app.services.imaging import restore_document


def test_restore_document_returns_a_clean_page():
    page = np.full((240, 160, 3), 245, dtype=np.uint8)
    page[40:48, 20:140] = 20
    result = restore_document(page)
    assert result["restored"].shape[2] == 3
    assert result["ocr_gray"].ndim == 2
    assert 0 <= result["damage_ratio"] <= 1
    assert result["size"][0] == 160
import fitz
import numpy as np

from app.services.imaging import read_image


def test_read_pdf_first_page_without_changing_original(tmp_path):
    document = fitz.open()
    page = document.new_page(width=200, height=300)
    page.insert_text((30, 50), "BOLETA 123")
    original = document.tobytes()
    document.close()
    path = tmp_path / "receipt.pdf"
    path.write_bytes(original)

    image = read_image(path)

    assert isinstance(image, np.ndarray)
    assert image.shape[0] > image.shape[1]
    assert path.read_bytes() == original
