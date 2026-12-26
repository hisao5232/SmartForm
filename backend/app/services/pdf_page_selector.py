"""
PDFから指定されたページだけを抽出するサービス。
"""

from io import BytesIO
from pypdf import PdfReader, PdfWriter

from app.exceptions import PermanentError


def extract_pdf_pages(pdf_bytes: bytes, page_numbers: list[int]) -> bytes:
    """
    PDFから指定ページだけを抽出する。

    page_numbersは元PDFの1始まりのページ番号。
    指定順序を維持して新しいPDFを作成する。
    """
    try:
        reader = PdfReader(BytesIO(pdf_bytes))

        if not page_numbers:
            raise PermanentError("抽出対象のPDFページが指定されていません")

        writer = PdfWriter()
        total_pages = len(reader.pages)

        for page_number in page_numbers:
            if (
                not isinstance(page_number, int)
                or isinstance(page_number, bool)
                or page_number < 1
                or page_number > total_pages
            ):
                raise PermanentError(
                    f"PDFページ番号が不正です: {page_number}"
                )

            writer.add_page(reader.pages[page_number - 1])

        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    except PermanentError:
        raise
    except Exception as e:
        raise PermanentError(f"PDFページ抽出に失敗しました: {e}") from e
