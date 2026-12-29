import unittest
from unittest.mock import patch, MagicMock, AsyncMock

from google.cloud import firestore, storage, tasks_v2

with patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     patch.object(storage, "Client", return_value=MagicMock()), \
     patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import (
        retry_document_ocr,
        ManualRetryRequest,
        prepare_manual_retry,
    )

from fastapi import HTTPException


class TestOCRManualRetry(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.document = {
            "status": "needs_review",
            "gcs_uri": "gs://test-bucket/temp/test.pdf",
            "filename": "test.pdf",
            "internal_page_numbers": [1, 3],
            "external_page_numbers": [2],
        }

    @patch("app.routers.ocr.tasks_service.create_ocr_task", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.queue_manual_ocr_retry", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_internal_retry_is_queued(
        self, mock_document, mock_queue, mock_create_task
    ):
        mock_document.return_value = self.document
        mock_queue.return_value = {
            "accepted": True,
            "gcs_uri": self.document["gcs_uri"],
            "filename": "test.pdf",
            "page_numbers": [1, 3],
            "selected_type": "internal",
            "request_id": "request-123",
        }

        with patch("app.routers.ocr.gcs_service.bucket_name", "test-bucket"):
            result = await retry_document_ocr(
                task_id="test-task",
                request=ManualRetryRequest(selected_type="internal"),
                current_user={"uid": "test-user"},
            )

        self.assertEqual(result["status"], "queued")
        self.assertEqual(result["page_numbers"], [1, 3])
        mock_queue.assert_awaited_once()
        mock_create_task.assert_awaited_once_with(
            gcs_uri=self.document["gcs_uri"],
            filename="test.pdf",
            task_id="test-task",
        )

    @patch("app.routers.ocr.get_external_companies")
    @patch("app.routers.ocr.tasks_service.create_ocr_task", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.queue_manual_ocr_retry", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_external_retry_uses_master_company(
        self, mock_document, mock_queue, mock_create_task, mock_companies
    ):
        mock_document.return_value = self.document
        mock_companies.return_value = (
            {
                "id": "company-a",
                "name": "株式会社テスト",
                "aliases": (),
                "ocr_prompt": "internal prompt",
            },
        )
        mock_queue.return_value = {
            "accepted": True,
            "gcs_uri": self.document["gcs_uri"],
            "filename": "test.pdf",
            "page_numbers": [2],
            "selected_type": "external",
            "request_id": "request-456",
        }

        with patch("app.routers.ocr.gcs_service.bucket_name", "test-bucket"):
            result = await retry_document_ocr(
                task_id="test-task",
                request=ManualRetryRequest(
                    selected_type="external",
                    company_id="company-a",
                ),
                current_user={"uid": "test-user"},
            )

        self.assertEqual(result["selected_type"], "external")
        mock_queue.assert_awaited_once_with(
            task_id="test-task",
            selected_type="external",
            company_id="company-a",
            company_name="株式会社テスト",
        )

    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_missing_document_returns_404(self, mock_document):
        mock_document.return_value = None

        with self.assertRaises(HTTPException) as context:
            await retry_document_ocr(
                "missing-task",
                ManualRetryRequest(selected_type="internal"),
                {"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 404)

    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_non_review_document_returns_409(self, mock_document):
        mock_document.return_value = {"status": "completed"}

        with self.assertRaises(HTTPException) as context:
            await retry_document_ocr(
                "completed-task",
                ManualRetryRequest(selected_type="internal"),
                {"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 409)

    @patch("app.routers.ocr.firestore_service.queue_manual_ocr_retry", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_invalid_page_number_is_rejected(
        self, mock_document, mock_queue
    ):
        document = dict(self.document)
        document["internal_page_numbers"] = [0, 2]
        mock_document.return_value = document

        with patch("app.routers.ocr.gcs_service.bucket_name", "test-bucket"):
            with self.assertRaises(HTTPException) as context:
                await retry_document_ocr(
                    "test-task",
                    ManualRetryRequest(selected_type="internal"),
                    {"uid": "test-user"},
                )

        self.assertEqual(context.exception.status_code, 400)
        mock_queue.assert_not_awaited()

    @patch("app.routers.ocr.firestore_service.queue_manual_ocr_retry", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_wrong_bucket_is_rejected(
        self, mock_document, mock_queue
    ):
        mock_document.return_value = self.document

        with patch("app.routers.ocr.gcs_service.bucket_name", "another-bucket"):
            with self.assertRaises(HTTPException) as context:
                await retry_document_ocr(
                    "test-task",
                    ManualRetryRequest(selected_type="internal"),
                    {"uid": "test-user"},
                )

        self.assertEqual(context.exception.status_code, 404)
        mock_queue.assert_not_awaited()

    @patch("app.routers.ocr.firestore_service.rollback_manual_ocr_retry", new_callable=AsyncMock)
    @patch("app.routers.ocr.tasks_service.create_ocr_task", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.queue_manual_ocr_retry", new_callable=AsyncMock)
    @patch("app.routers.ocr.firestore_service.get_task_document", new_callable=AsyncMock)
    async def test_cloud_task_failure_rolls_back(
        self, mock_document, mock_queue, mock_create_task, mock_rollback
    ):
        mock_document.return_value = self.document
        mock_queue.return_value = {
            "accepted": True,
            "gcs_uri": self.document["gcs_uri"],
            "filename": "test.pdf",
            "page_numbers": [1, 3],
            "request_id": "request-789",
        }
        mock_create_task.side_effect = RuntimeError("Cloud Tasks error")

        with patch("app.routers.ocr.gcs_service.bucket_name", "test-bucket"):
            with self.assertRaises(HTTPException) as context:
                await retry_document_ocr(
                    "test-task",
                    ManualRetryRequest(selected_type="internal"),
                    {"uid": "test-user"},
                )

        self.assertEqual(context.exception.status_code, 503)
        mock_rollback.assert_awaited_once_with(
            task_id="test-task",
            request_id="request-789",
        )


    def test_prepare_internal_manual_retry(self):
        from app.exceptions import PermanentError

        document = {
            "retry_selected_type": "internal",
            "retry_page_numbers": [1, 3],
            "internal_page_numbers": [1, 3],
            "external_page_numbers": [2],
            "excluded_page_numbers": [4],
        }

        result = prepare_manual_retry(document)

        self.assertEqual(result["document_type"], "internal_report")
        self.assertEqual(result["page_numbers"], [1, 3])
        self.assertEqual(result["internal_page_numbers"], [1, 3])
        self.assertEqual(result["external_page_numbers"], [])
        self.assertIsNone(result["company"])
        self.assertEqual(
            result["metadata"]["classification_status"],
            "manual_selection",
        )

    @patch("app.routers.ocr.get_external_companies")
    def test_prepare_external_manual_retry(self, mock_companies):
        mock_companies.return_value = (
            {
                "id": "company-a",
                "name": "株式会社テスト",
                "aliases": (),
                "ocr_prompt": "test prompt",
            },
        )
        document = {
            "retry_selected_type": "external",
            "retry_company_id": "company-a",
            "retry_page_numbers": [2],
            "internal_page_numbers": [1],
            "external_page_numbers": [2],
            "excluded_page_numbers": [3],
        }

        result = prepare_manual_retry(document)

        self.assertEqual(result["document_type"], "external_report")
        self.assertEqual(result["page_numbers"], [2])
        self.assertEqual(result["company"]["name"], "株式会社テスト")
        self.assertEqual(
            result["metadata"]["matched_company_id"],
            "company-a",
        )

    def test_prepare_manual_retry_rejects_page_outside_original_selection(self):
        from app.exceptions import PermanentError

        document = {
            "retry_selected_type": "internal",
            "retry_page_numbers": [2],
            "internal_page_numbers": [1],
            "external_page_numbers": [2],
        }

        with self.assertRaises(PermanentError):
            prepare_manual_retry(document)

    def test_prepare_manual_retry_rejects_duplicate_pages(self):
        from app.exceptions import PermanentError

        document = {
            "retry_selected_type": "internal",
            "retry_page_numbers": [1, 1],
            "internal_page_numbers": [1],
            "external_page_numbers": [2],
        }

        with self.assertRaises(PermanentError):
            prepare_manual_retry(document)

    @patch("app.routers.ocr.get_external_companies", return_value=())
    def test_prepare_manual_retry_rejects_unknown_company(self, mock_companies):
        from app.exceptions import PermanentError

        document = {
            "retry_selected_type": "external",
            "retry_company_id": "missing-company",
            "retry_page_numbers": [2],
            "internal_page_numbers": [1],
            "external_page_numbers": [2],
        }

        with self.assertRaises(PermanentError):
            prepare_manual_retry(document)


if __name__ == "__main__":
    unittest.main()
