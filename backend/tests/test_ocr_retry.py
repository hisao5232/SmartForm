import unittest
from io import BytesIO

from pypdf import PdfWriter
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.exceptions import TransientError



def make_test_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()

def make_internal_classification():
    return {
        "pages": [{
            "page_number": 1,
            "document_type": "internal_report",
            "title": "修理報告書",
            "issuer_company_name": None,
        }]
    }

# ルーター読み込み時のGoogle Cloudクライアント初期化を回避する
with patch("google.cloud.firestore.AsyncClient"), \
     patch("google.cloud.storage.Client"), \
     patch("google.cloud.tasks_v2.CloudTasksClient"):
    from app.routers.ocr import TaskPayload, process_ocr_task


class TestOCRRetryHandling(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.payload = TaskPayload(
            gcs_uri="gs://test-bucket/test.pdf",
            filename="test.pdf",
            task_id="test-task",
        )

    @patch("app.routers.ocr.firestore_service")
    @patch("app.routers.ocr.gcs_service")
    @patch("app.routers.ocr.gemini_service")
    async def test_transient_error_retries_before_limit(
        self, gemini, gcs, firestore
    ):
        firestore.get_task_document = AsyncMock(return_value=None)
        firestore.update_upload_status = AsyncMock()
        gcs.download_bytes = AsyncMock(return_value=make_test_pdf())
        gemini.classify_pages = AsyncMock(
            return_value=make_internal_classification()
        )
        gemini.transcribe_pdf = AsyncMock(
            side_effect=TransientError("temporary error")
        )

        with self.assertRaises(HTTPException) as context:
            await process_ocr_task(
                self.payload, task_claims={}, retry_count=98
            )

        self.assertEqual(context.exception.status_code, 500)
        firestore.save_failed_task.assert_not_called()

    @patch("app.routers.ocr.save_final_failure", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service")
    @patch("app.routers.ocr.gcs_service")
    @patch("app.routers.ocr.gemini_service")
    async def test_transient_error_stops_at_retry_limit(
        self, gemini, gcs, firestore, save_final
    ):
        firestore.get_task_document = AsyncMock(return_value=None)
        firestore.update_upload_status = AsyncMock()
        gcs.download_bytes = AsyncMock(return_value=make_test_pdf())
        gemini.classify_pages = AsyncMock(
            return_value=make_internal_classification()
        )
        gemini.transcribe_pdf = AsyncMock(
            side_effect=TransientError("temporary error")
        )
        save_final.return_value = {"status": "failed"}

        result = await process_ocr_task(
            self.payload, task_claims={}, retry_count=99
        )

        self.assertEqual(result["status"], "failed")
        save_final.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
    