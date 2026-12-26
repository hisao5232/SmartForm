import pytest

from app.exceptions import PermanentError
from app.services.document_page_selector import select_ocr_pages


def make_page(number, document_type, company=None):
    return {
        "page_number": number,
        "document_type": document_type,
        "title": None,
        "issuer_company_name": company,
    }


def test_internal_report_takes_priority_over_external_report():
    result = select_ocr_pages({
        "pages": [
            make_page(1, "external_report", "株式会社A"),
            make_page(2, "repair_receipt", "株式会社B"),
            make_page(3, "internal_report"),
            make_page(4, "external_report", "株式会社C"),
        ]
    })

    assert result["document_type"] == "internal_report"
    assert result["page_numbers"] == [3]
    assert result["company_names"] == []


def test_external_report_selected_when_no_internal_report():
    result = select_ocr_pages({
        "pages": [
            make_page(1, "repair_receipt"),
            make_page(2, "external_report", "株式会社A"),
            make_page(3, "other"),
            make_page(4, "external_report", "株式会社A"),
        ]
    })

    assert result["document_type"] == "external_report"
    assert result["page_numbers"] == [2, 4]
    assert result["company_names"] == ["株式会社A", "株式会社A"]


def test_repair_receipt_is_always_excluded():
    result = select_ocr_pages({
        "pages": [
            make_page(1, "repair_receipt"),
            make_page(2, "other"),
        ]
    })

    assert result["document_type"] == "unknown"
    assert result["page_numbers"] == []
    assert result["company_names"] == []


def test_unknown_page_is_excluded():
    result = select_ocr_pages({
        "pages": [
            make_page(1, "unknown"),
            make_page(2, "external_report", "株式会社A"),
        ]
    })

    assert result["page_numbers"] == [2]


def test_selected_pages_are_sorted_by_page_number():
    result = select_ocr_pages({
        "pages": [
            make_page(3, "external_report", "株式会社A"),
            make_page(1, "external_report", "株式会社A"),
            make_page(2, "other"),
        ]
    })

    assert result["page_numbers"] == [1, 3]


@pytest.mark.parametrize("pages", [None, [], "invalid"])
def test_invalid_pages_raises_error(pages):
    with pytest.raises(PermanentError):
        select_ocr_pages({"pages": pages})


def test_duplicate_page_number_raises_error():
    with pytest.raises(PermanentError):
        select_ocr_pages({
            "pages": [
                make_page(1, "internal_report"),
                make_page(1, "external_report", "株式会社A"),
            ]
        })


def test_invalid_document_type_raises_error():
    with pytest.raises(PermanentError):
        select_ocr_pages({
            "pages": [
                make_page(1, "unexpected"),
            ]
        })
