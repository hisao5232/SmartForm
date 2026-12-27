"""
ページ分類結果からOCR対象ページを決定する。
"""

from app.exceptions import PermanentError


SUPPORTED_TYPES = {
    "internal_report",
    "external_report",
    "repair_receipt",
    "other",
    "unknown",
}


def select_ocr_pages(classification: dict) -> dict:
    """
    ページ分類結果から社内・外部それぞれのOCR対象ページを決定する。

    repair_receipt、other、unknownはOCR対象から除外する。
    """
    pages = classification.get("pages")

    if not isinstance(pages, list) or not pages:
        raise PermanentError("ページ分類結果にページ情報がありません")

    normalized_pages = []
    seen_page_numbers = set()

    for page in pages:
        if not isinstance(page, dict):
            raise PermanentError("ページ分類結果に不正なページ情報があります")

        page_number = page.get("page_number")
        document_type = page.get("document_type")

        if (
            not isinstance(page_number, int)
            or isinstance(page_number, bool)
            or page_number < 1
            or page_number in seen_page_numbers
        ):
            raise PermanentError(
                f"ページ番号が不正または重複しています: {page_number}"
            )

        if document_type not in SUPPORTED_TYPES:
            raise PermanentError(
                f"未対応のページ分類です: {document_type}"
            )

        seen_page_numbers.add(page_number)
        normalized_pages.append(page)

    normalized_pages.sort(key=lambda page: page["page_number"])

    internal_pages = [
        page for page in normalized_pages
        if page["document_type"] == "internal_report"
    ]
    external_pages = [
        page for page in normalized_pages
        if page["document_type"] == "external_report"
    ]

    internal_page_numbers = [
        page["page_number"] for page in internal_pages
    ]
    external_page_numbers = [
        page["page_number"] for page in external_pages
    ]

    external_company_names = [
        page["issuer_company_name"].strip()
        for page in external_pages
        if isinstance(page.get("issuer_company_name"), str)
        and page["issuer_company_name"].strip()
    ]

    excluded_page_numbers = [
        page["page_number"]
        for page in normalized_pages
        if page["document_type"] not in (
            "internal_report",
            "external_report",
        )
    ]

    if internal_pages and external_pages:
        document_type = "mixed"
    elif internal_pages:
        document_type = "internal_report"
    elif external_pages:
        document_type = "external_report"
    else:
        document_type = "unknown"

    # 既存呼び出し元との互換性のため、従来のキーも維持する。
    selected_page_numbers = sorted(
        internal_page_numbers + external_page_numbers
    )

    return {
        "document_type": document_type,
        "page_numbers": selected_page_numbers,
        "company_names": external_company_names,
        "internal_page_numbers": internal_page_numbers,
        "external_page_numbers": external_page_numbers,
        "external_company_names": external_company_names,
        "excluded_page_numbers": excluded_page_numbers,
        "pages": normalized_pages,
    }
