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
    ページ分類結果からOCR対象を決定する。

    社内修理報告書が存在する場合は社内報告書を優先する。
    存在しない場合だけ外部報告書を対象にする。
    修理受品書などは常に除外する。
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

    internal_pages = [
        page for page in normalized_pages
        if page["document_type"] == "internal_report"
    ]

    if internal_pages:
        selected_type = "internal_report"
        selected_pages = internal_pages
    else:
        selected_type = "external_report"
        selected_pages = [
            page for page in normalized_pages
            if page["document_type"] == "external_report"
        ]

    selected_pages.sort(key=lambda page: page["page_number"])

    return {
        "document_type": selected_type if selected_pages else "unknown",
        "page_numbers": [
            page["page_number"] for page in selected_pages
        ],
        "company_names": [
            page["issuer_company_name"].strip()
            for page in selected_pages
            if selected_type == "external_report"
            and isinstance(page.get("issuer_company_name"), str)
            and page["issuer_company_name"].strip()
        ],
        "pages": normalized_pages,
    }
