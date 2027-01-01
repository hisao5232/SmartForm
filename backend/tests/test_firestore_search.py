from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

with patch("google.cloud.firestore.AsyncClient"):
    from app.services.firestore_service import FirestoreService


@pytest.fixture
def search_service():
    service = FirestoreService.__new__(FirestoreService)

    documents = [
        {
            "id": "internal-1",
            "status": "completed",
            "extracted_data": {
                "parts_list": [
                    {
                        "part_name": "内部フィルター",
                        "part_no": "INT-001",
                        "supplier": "内部商事",
                    }
                ]
            },
        },
        {
            "id": "external-1",
            "status": "completed",
            "document_type": "external_document",
            "extracted_data": {},
            "external_extracted_data": {
                "parts_list": [
                    {
                        "part_name": "外注ポンプ",
                        "part_no": "EXT-002",
                    }
                ]
            },
        },
    ]

    docs = [
        SimpleNamespace(to_dict=lambda data=data: data.copy())
        for data in documents
    ]

    query = Mock()
    query.where.return_value = query
    query.order_by.return_value = query
    query.get = AsyncMock(return_value=docs)

    collection = Mock()
    collection.where.return_value = query
    service.db = Mock()
    service.db.collection.return_value = collection

    return service


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("part_name", "外注ポンプ"),
        ("part_no", "EXT-002"),
    ],
)
async def test_search_documents_finds_external_parts(
    search_service, field, value
):
    results = await search_service.search_documents(
        search_params={field: value}
    )

    assert [doc["id"] for doc in results] == ["external-1"]


@pytest.mark.asyncio
async def test_search_documents_finds_internal_parts(search_service):
    results = await search_service.search_documents(
        search_params={"part_name": "内部フィルター"}
    )

    assert [doc["id"] for doc in results] == ["internal-1"]


@pytest.mark.asyncio
async def test_search_documents_without_filters_returns_both_types(
    search_service,
):
    results = await search_service.search_documents(search_params={})

    assert [doc["id"] for doc in results] == [
        "internal-1",
        "external-1",
    ]
