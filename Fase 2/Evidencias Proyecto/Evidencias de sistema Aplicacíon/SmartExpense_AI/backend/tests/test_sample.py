from app.services.sample_receipt import render_sample_image


def test_sample_receipt_is_a_readable_page():
    image = render_sample_image()
    assert image.mode == "RGB"
    assert image.size[0] >= 640
    assert image.size[1] >= 1000
