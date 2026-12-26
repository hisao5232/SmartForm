from io import BytesIO

import pytest
from pypdf import PdfReader, PdfWriter

from app.exceptions import PermanentError
from app.services.pdf_page_selector import extract_pdf_pages


def create_test_pdf(page_count: int = 3) -> bytes:
    writer = PdfWriter()

    for _ in range(page_count):
        writer.add_blank_page(width=300, height=300)

    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_extract_selected_pages():
    original = create_test_pdf(3)

    extracted = extract_pdf_pages(original, [1, 3])
    reader = PdfReader(BytesIO(extracted))

    assert len(reader.pages) == 2


def test_extract_single_page():
    original = create_test_pdf(3)

    extracted = extract_pdf_pages(original, [2])
    reader = PdfReader(BytesIO(extracted))

    assert len(reader.pages) == 1


def test_extract_pages_preserves_requested_order():
    original = create_test_pdf(3)

    extracted = extract_pdf_pages(original, [3, 1])
    reader = PdfReader(BytesIO(extracted))

    assert len(reader.pages) == 2


def test_empty_page_numbers_raises_error():
    original = create_test_pdf(3)

    with pytest.raises(PermanentError):
        extract_pdf_pages(original, [])


@pytest.mark.parametrize("page_numbers", [[0], [4], [-1]])
def test_invalid_page_number_raises_error(page_numbers):
    original = create_test_pdf(3)

    with pytest.raises(PermanentError):
        extract_pdf_pages(original, page_numbers)
