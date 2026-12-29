import unittest
from unittest.mock import patch, MagicMock, AsyncMock

from google.cloud import firestore, storage, tasks_v2

# Google Cloudクライアントの初期化を回避
with patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     patch.object(storage, "Client", return_value=MagicMock()), \
     patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import preview_document

from fastapi import HTTPException


class TestOCRPreview(unittest.IsolatedAsyncioTestCase):

    @patch(
        "app.routers.ocr.gcs_service.download_bytes",
        new_callable=AsyncMock,
    )
    @patch(
        "app.routers.ocr.firestore_service.get_task_document",
        new_callable=AsyncMock,
    )
    async def test_preview_returns_pdf(
        self, mock_document, mock_download
    ):
        mock_document.return_value = {
            "status": "needs_review",
            "gcs_uri": (
                "gs://smartform-app-2026-temp-pdfs/temp/test.pdf"
            ),
        }
        mock_download.return_value = b"%PDF-test"

        result = await preview_document(
            task_id="test-task",
            current_user={"uid": "test-user"},
        )

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.media_type, "application/pdf")
        self.assertEqual(result.body, b"%PDF-test")
        self.assertEqual(
            result.headers["content-disposition"],
            'inline; filename="preview.pdf"',
        )
        self.assertEqual(
            result.headers["cache-control"],
            "no-store",
        )
        mock_download.assert_awaited_once_with(
            "gs://smartform-app-2026-temp-pdfs/temp/test.pdf"
        )

    @patch(
        "app.routers.ocr.firestore_service.get_task_document",
        new_callable=AsyncMock,
    )
    async def test_missing_document_returns_404(self, mock_document):
        mock_document.return_value = None

        with self.assertRaises(HTTPException) as context:
            await preview_document(
                task_id="missing-task",
                current_user={"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 404)

    @patch(
        "app.routers.ocr.firestore_service.get_task_document",
        new_callable=AsyncMock,
    )
    async def test_non_review_document_returns_403(self, mock_document):
        mock_document.return_value = {"status": "completed"}

        with self.assertRaises(HTTPException) as context:
            await preview_document(
                task_id="completed-task",
                current_user={"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 403)

    @patch(
        "app.routers.ocr.firestore_service.get_task_document",
        new_callable=AsyncMock,
    )
    async def test_missing_gcs_uri_returns_404(self, mock_document):
        mock_document.return_value = {"status": "needs_review"}

        with self.assertRaises(HTTPException) as context:
            await preview_document(
                task_id="test-task",
                current_user={"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 404)

    @patch(
        "app.routers.ocr.gcs_service.download_bytes",
        new_callable=AsyncMock,
    )
    @patch(
        "app.routers.ocr.firestore_service.get_task_document",
        new_callable=AsyncMock,
    )
    async def test_different_bucket_uri_returns_404(
        self, mock_document, mock_download
    ):
        mock_document.return_value = {
            "status": "needs_review",
            "gcs_uri": "gs://another-bucket/temp/test.pdf",
        }

        with self.assertRaises(HTTPException) as context:
            await preview_document(
                task_id="test-task",
                current_user={"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 404)
        mock_download.assert_not_awaited()

    @patch(
        "app.routers.ocr.gcs_service.download_bytes",
        new_callable=AsyncMock,
    )
    @patch(
        "app.routers.ocr.firestore_service.get_task_document",
        new_callable=AsyncMock,
    )
    async def test_download_failure_returns_500(
        self, mock_document, mock_download
    ):
        mock_document.return_value = {
            "status": "needs_review",
            "gcs_uri": (
                "gs://smartform-app-2026-temp-pdfs/temp/test.pdf"
            ),
        }
        mock_download.side_effect = RuntimeError("GCS error")

        with self.assertRaises(HTTPException) as context:
            await preview_document(
                task_id="test-task",
                current_user={"uid": "test-user"},
            )

        self.assertEqual(context.exception.status_code, 500)


if __name__ == "__main__":
    unittest.main()
