import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from google.cloud import firestore, storage, tasks_v2
from app.exceptions import PermanentError, TransientError

with patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     patch.object(storage, "Client", return_value=MagicMock()), \
     patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import TaskPayload, process_ocr_task


def make_manual_document(selected_type="internal"):
    return {
        "status": "queued",
        "manual_retry": True,
        "retry_request_id": "request-123",
        "retry_selected_type": selected_type,
        "retry_company_id": "company-a" if selected_type == "external" else None,
        "retry_page_numbers": [1] if selected_type == "internal" else [2],
        "internal_page_numbers": [1],
        "external_page_numbers": [2],
        "excluded_page_numbers": [3],
    }


def make_result():
    return {
        "raw_text": "テストOCR結果",
        "extracted_data": {"date": "2026-12-30"},
    }


class TestOCRManualRetryWorker(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.payload = TaskPayload(
            gcs_uri="gs://test-bucket/temp/test.pdf",
            filename="test.pdf",
            task_id="test-task",
        )

    @patch("app.routers.ocr.firestore_service")
    @patch("app.routers.ocr.gcs_service")
    @patch("app.routers.ocr.gemini_service")
    @patch("app.routers.ocr.extract_pdf_pages")
    async def test_internal_retry_skips_classification_and_uses_selected_pages(
        self, extract_pages, gemini, gcs, firestore
    ):
        firestore.get_task_document = AsyncMock(
            return_value=make_manual_document("internal")
        )
        firestore.update_upload_status = AsyncMock()
        firestore.save_transcription = AsyncMock(return_value="test-task")
        gcs.download_bytes = AsyncMock(return_value=b"original-pdf")
        gcs.delete_file = AsyncMock()
        extract_pages.return_value = b"selected-page"
        gemini.transcribe_pdf = AsyncMock(return_value=make_result())

        result = await process_ocr_task(
            self.payload, task_claims={}, retry_count=0
        )

        self.assertEqual(result["status"], "success")
        gemini.classify_pages.assert_not_called()
        extract_pages.assert_called_once_with(b"original-pdf", [1])
        gemini.transcribe_pdf.assert_awaited_once_with(b"selected-page")
        gemini.transcribe_external_pdf.assert_not_called()
        firestore.save_transcription.assert_awaited_once()

        saved_metadata = firestore.save_transcription.await_args.kwargs["metadata"]
        self.assertFalse(saved_metadata["manual_retry"])
        self.assertEqual(saved_metadata["retry_page_numbers"], [])
        self.assertIsNone(saved_metadata["retry_request_id"])
        self.assertEqual(saved_metadata["external_extracted_data"], {})

        gcs.delete_file.assert_awaited_once_with(self.payload.gcs_uri)

    @patch("app.routers.ocr.get_external_companies")
    @patch("app.routers.ocr.firestore_service")
    @patch("app.routers.ocr.gcs_service")
    @patch("app.routers.ocr.gemini_service")
    @patch("app.routers.ocr.extract_pdf_pages")
    async def test_external_retry_uses_master_company_without_classification(
        self, extract_pages, gemini, gcs, firestore, companies
    ):
        firestore.get_task_document = AsyncMock(
            return_value=make_manual_document("external")
        )
        firestore.update_upload_status = AsyncMock()
        firestore.save_transcription = AsyncMock(return_value="test-task")
        gcs.download_bytes = AsyncMock(return_value=b"original-pdf")
        gcs.delete_file = AsyncMock()
        extract_pages.return_value = b"selected-page"

        company = {
            "id": "company-a",
            "name": "株式会社テスト",
            "aliases": (),
            "ocr_prompt": "test prompt",
        }
        companies.return_value = (company,)
        gemini.transcribe_external_pdf = AsyncMock(return_value=make_result())

        result = await process_ocr_task(
            self.payload, task_claims={}, retry_count=0
        )

        self.assertEqual(result["status"], "success")
        gemini.classify_pages.assert_not_called()
        extract_pages.assert_called_once_with(b"original-pdf", [2])
        gemini.transcribe_external_pdf.assert_awaited_once_with(
            b"selected-page", company
        )
        gemini.transcribe_pdf.assert_not_called()

        saved_metadata = firestore.save_transcription.await_args.kwargs["metadata"]
        self.assertEqual(saved_metadata["matched_company_id"], "company-a")
        self.assertFalse(saved_metadata["manual_retry"])
        gcs.delete_file.assert_awaited_once_with(self.payload.gcs_uri)

    @patch("app.routers.ocr.firestore_service")
    @patch("app.routers.ocr.gcs_service")
    @patch("app.routers.ocr.gemini_service")
    @patch("app.routers.ocr.extract_pdf_pages")
    async def test_permanent_error_restores_review_without_deleting_pdf(
        self, extract_pages, gemini, gcs, firestore
    ):
        firestore.get_task_document = AsyncMock(
            return_value=make_manual_document("internal")
        )
        firestore.update_upload_status = AsyncMock()
        firestore.restore_manual_retry_to_review = AsyncMock(return_value=True)
        gcs.download_bytes = AsyncMock(return_value=b"original-pdf")
        gcs.delete_file = AsyncMock()
        extract_pages.return_value = b"selected-page"
        gemini.transcribe_pdf = AsyncMock(
            side_effect=PermanentError("invalid document")
        )

        result = await process_ocr_task(
            self.payload, task_claims={}, retry_count=0
        )

        self.assertEqual(result["status"], "needs_review")
        firestore.restore_manual_retry_to_review.assert_awaited_once_with(
            "test-task", "request-123", "invalid document"
        )
        firestore.save_failed_task.assert_not_called()
        gcs.delete_file.assert_not_awaited()

    @patch("app.routers.ocr.firestore_service")
    @patch("app.routers.ocr.gcs_service")
    @patch("app.routers.ocr.gemini_service")
    @patch("app.routers.ocr.extract_pdf_pages")
    async def test_retry_limit_restores_review_without_deleting_pdf(
        self, extract_pages, gemini, gcs, firestore
    ):
        firestore.get_task_document = AsyncMock(
            return_value=make_manual_document("internal")
        )
        firestore.update_upload_status = AsyncMock()
        firestore.restore_manual_retry_to_review = AsyncMock(return_value=True)
        gcs.download_bytes = AsyncMock(return_value=b"original-pdf")
        gcs.delete_file = AsyncMock()
        extract_pages.return_value = b"selected-page"
        gemini.transcribe_pdf = AsyncMock(
            side_effect=TransientError("temporary error")
        )

        result = await process_ocr_task(
            self.payload, task_claims={}, retry_count=99
        )

        self.assertEqual(result["status"], "needs_review")
        firestore.restore_manual_retry_to_review.assert_awaited_once()
        firestore.save_failed_task.assert_not_called()
        gcs.delete_file.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
