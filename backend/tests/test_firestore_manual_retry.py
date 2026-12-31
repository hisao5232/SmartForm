from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

with patch("google.cloud.firestore.AsyncClient"):
    from app.services.firestore_service import FirestoreService


@pytest.fixture
def retry_context():
    service = FirestoreService.__new__(FirestoreService)

    doc_ref = Mock()
    transaction = Mock()

    service.db = Mock()
    service.db.collection.return_value.document.return_value = doc_ref
    service.db.transaction.return_value = transaction

    return service, doc_ref, transaction


def setup_snapshot(transaction, data, exists=True):
    async def snapshots():
        yield SimpleNamespace(
            exists=exists,
            to_dict=lambda: data,
        )

    async def get_snapshot(doc_ref):
        return snapshots()

    transaction.get.side_effect = get_snapshot


@pytest.mark.asyncio
async def test_queue_internal_retry(retry_context):
    service, doc_ref, transaction = retry_context

    setup_snapshot(
        transaction,
        {
            "status": "needs_review",
            "gcs_uri": "gs://test-bucket/temp/test.pdf",
            "filename": "test.pdf",
            "internal_page_numbers": [1, 3],
            "external_page_numbers": [2],
        },
    )

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.queue_manual_ocr_retry(
            "test-task",
            "internal",
        )

    assert result["accepted"] is True
    assert result["page_numbers"] == [1, 3]
    assert result["selected_type"] == "internal"

    updates = transaction.update.call_args.args[1]
    assert updates["status"] == "queued"
    assert updates["manual_retry"] is True
    assert updates["retry_page_numbers"] == [1, 3]


@pytest.mark.asyncio
async def test_queue_external_retry(retry_context):
    service, doc_ref, transaction = retry_context

    setup_snapshot(
        transaction,
        {
            "status": "needs_review",
            "gcs_uri": "gs://test-bucket/temp/test.pdf",
            "filename": "test.pdf",
            "external_page_numbers": [2],
        },
    )

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.queue_manual_ocr_retry(
            "test-task",
            "external",
            company_id="company-a",
            company_name="株式会社テスト",
        )

    assert result["accepted"] is True
    assert result["page_numbers"] == [2]

    updates = transaction.update.call_args.args[1]
    assert updates["retry_company_id"] == "company-a"
    assert updates["retry_company_name"] == "株式会社テスト"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("data", "selected_type", "company_id", "reason"),
    [
        (
            {"status": "completed", "gcs_uri": "gs://test-bucket/a.pdf"},
            "internal",
            None,
            "invalid_status",
        ),
        (
            {"status": "needs_review"},
            "internal",
            None,
            "missing_gcs_uri",
        ),
        (
            {
                "status": "needs_review",
                "gcs_uri": "gs://test-bucket/a.pdf",
                "internal_page_numbers": [],
            },
            "internal",
            None,
            "no_pages",
        ),
        (
            {
                "status": "needs_review",
                "gcs_uri": "gs://test-bucket/a.pdf",
                "external_page_numbers": [1],
            },
            "external",
            None,
            "missing_company",
        ),
    ],
)
async def test_reject_invalid_retry(
    retry_context, data, selected_type, company_id, reason
):
    service, doc_ref, transaction = retry_context
    setup_snapshot(transaction, data)

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.queue_manual_ocr_retry(
            "test-task",
            selected_type,
            company_id=company_id,
        )

    assert result == {"accepted": False, "reason": reason}
    transaction.update.assert_not_called()


@pytest.mark.asyncio
async def test_reject_missing_document(retry_context):
    service, doc_ref, transaction = retry_context
    setup_snapshot(transaction, None, exists=False)

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.queue_manual_ocr_retry(
            "missing-task",
            "internal",
        )

    assert result == {"accepted": False, "reason": "not_found"}
    transaction.update.assert_not_called()


@pytest.mark.asyncio
async def test_reject_invalid_selected_type(retry_context):
    service, doc_ref, transaction = retry_context

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.queue_manual_ocr_retry(
            "test-task",
            "unknown",
        )

    assert result == {"accepted": False, "reason": "invalid_type"}
    transaction.update.assert_not_called()


@pytest.mark.asyncio
async def test_rollback_manual_retry_success(retry_context):
    service, doc_ref, transaction = retry_context
    setup_snapshot(
        transaction,
        {
            "status": "queued",
            "retry_request_id": "request-123",
            "manual_retry": True,
        },
    )

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.rollback_manual_ocr_retry(
            "test-task",
            "request-123",
        )

    assert result is True
    updates = transaction.update.call_args.args[1]
    assert updates["status"] == "needs_review"
    assert updates["manual_retry"] is False
    assert updates["retry_request_id"] is None
    assert updates["retry_page_numbers"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    [
        {
            "status": "queued",
            "retry_request_id": "another-request",
        },
        {
            "status": "processing",
            "retry_request_id": "request-123",
        },
    ],
)
async def test_rollback_manual_retry_rejects_mismatch(retry_context, data):
    service, doc_ref, transaction = retry_context
    setup_snapshot(transaction, data)

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.rollback_manual_ocr_retry(
            "test-task",
            "request-123",
        )

    assert result is False
    transaction.update.assert_not_called()


@pytest.mark.asyncio
async def test_rollback_manual_retry_missing_document(retry_context):
    service, doc_ref, transaction = retry_context
    setup_snapshot(transaction, None, exists=False)

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.rollback_manual_ocr_retry(
            "missing-task",
            "request-123",
        )

    assert result is False
    transaction.update.assert_not_called()


@pytest.mark.asyncio
async def test_restore_manual_retry_to_review_success(retry_context):
    service, doc_ref, transaction = retry_context
    setup_snapshot(
        transaction,
        {
            "status": "processing",
            "manual_retry": True,
            "retry_request_id": "request-123",
            "gcs_uri": "gs://test-bucket/original.pdf",
            "internal_page_numbers": [1, 3],
        },
    )

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.restore_manual_retry_to_review(
            "test-task",
            "request-123",
            "OCR failed",
        )

    assert result is True
    updates = transaction.update.call_args.args[1]
    assert updates["status"] == "needs_review"
    assert updates["manual_retry"] is False
    assert updates["retry_request_id"] is None
    assert updates["error"] == "OCR failed"
    assert updates["retry_page_numbers"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    [
        {
            "status": "processing",
            "manual_retry": True,
            "retry_request_id": "another-request",
        },
        {
            "status": "processing",
            "manual_retry": False,
            "retry_request_id": "request-123",
        },
        {
            "status": "queued",
            "manual_retry": True,
            "retry_request_id": "request-123",
        },
    ],
)
async def test_restore_manual_retry_rejects_mismatch(retry_context, data):
    service, doc_ref, transaction = retry_context
    setup_snapshot(transaction, data)

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.restore_manual_retry_to_review(
            "test-task",
            "request-123",
            "OCR failed",
        )

    assert result is False
    transaction.update.assert_not_called()


@pytest.mark.asyncio
async def test_restore_manual_retry_missing_document(retry_context):
    service, doc_ref, transaction = retry_context
    setup_snapshot(transaction, None, exists=False)

    with patch(
        "app.services.firestore_service.firestore.async_transactional",
        side_effect=lambda func: func,
    ):
        result = await service.restore_manual_retry_to_review(
            "missing-task",
            "request-123",
            "OCR failed",
        )

    assert result is False
    transaction.update.assert_not_called()
