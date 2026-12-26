from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

# Firestoreクライアントの初期化を回避する
with patch('google.cloud.firestore.AsyncClient'):
    from app.services.firestore_service import FirestoreService


@pytest.fixture
def firestore_service():
    service = FirestoreService.__new__(FirestoreService)

    doc_ref = Mock()
    doc_ref.get = AsyncMock(
        return_value=SimpleNamespace(
            exists=False,
            to_dict=lambda: None,
        )
    )
    doc_ref.set = AsyncMock()

    service.db = Mock()
    service.db.collection.return_value.document.return_value = doc_ref

    return service, doc_ref


@pytest.mark.asyncio
async def test_save_needs_review(firestore_service):
    service, doc_ref = firestore_service

    result = await service.save_needs_review(
        task_id="test-task",
        filename="test.pdf",
        document_type="external_document",
        detected_company_name="未登録会社",
        classification_status="not_found",
    )

    assert result == "test-task"
    doc_ref.set.assert_awaited_once()

    data = doc_ref.set.await_args.args[0]
    assert data["status"] == "needs_review"
    assert data["document_type"] == "external_document"
    assert data["detected_company_name"] == "未登録会社"
    assert data["classification_status"] == "not_found"
    assert data["matched_company_id"] is None
    assert data["matched_company_name"] is None
    assert data["extracted_data"] == {}
    assert doc_ref.set.await_args.kwargs["merge"] is True


@pytest.mark.asyncio
async def test_save_needs_review_with_matched_company(firestore_service):
    service, doc_ref = firestore_service

    await service.save_needs_review(
        task_id="test-task",
        filename="test.pdf",
        document_type="external_document",
        detected_company_name="ナカムラタイヤ",
        classification_status="matched",
        matched_company={
            "id": "nakamura_tire",
            "name": "有限会社ナカムラタイヤ",
        },
    )

    data = doc_ref.set.await_args.args[0]
    assert data["matched_company_id"] == "nakamura_tire"
    assert data["matched_company_name"] == "有限会社ナカムラタイヤ"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["completed", "needs_review"])
async def test_save_needs_review_does_not_overwrite_existing(
    firestore_service, status
):
    service, doc_ref = firestore_service
    doc_ref.get.return_value = SimpleNamespace(
        exists=True,
        to_dict=lambda: {"status": status},
    )

    result = await service.save_needs_review(
        task_id="test-task",
        filename="test.pdf",
        document_type="unknown",
        detected_company_name=None,
        classification_status="unreadable",
    )

    assert result == "test-task"
    doc_ref.set.assert_not_awaited()
