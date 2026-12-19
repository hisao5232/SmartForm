import unittest
from unittest.mock import patch, MagicMock, AsyncMock
from unittest import mock

from google.cloud import firestore, storage, tasks_v2

# テスト時は実際のGoogle Cloud認証を行わない
with mock.patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     mock.patch.object(storage, "Client", return_value=MagicMock()), \
     mock.patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import get_analytics

from fastapi import HTTPException


class TestAnalyticsAPI(unittest.IsolatedAsyncioTestCase):

    @patch(
        "app.routers.ocr.firestore_service.get_machine_category_staff_analytics",
        new_callable=AsyncMock,
    )
    async def test_all_filters_are_forwarded(self, mock_analytics):
        mock_analytics.return_value = {"重機": {"total": 1, "staff": []}}

        result = await get_analytics(
            start_date="2026-12-01",
            end_date="2026-12-31",
            machine_category="重機",
            machine_name="RX306",
            repair_staff="田中",
            customer_type="own_lease",
            repair_location_type="on_site",
            has_tokujiken=True,
            current_user={"uid": "test-user"},
        )

        self.assertIn("results", result)
        mock_analytics.assert_awaited_once_with(
            start_date="2026-12-01",
            end_date="2026-12-31",
            machine_category="重機",
            machine_name="RX306",
            repair_staff="田中",
            customer_type="own_lease",
            repair_location_type="on_site",
            has_tokujiken=True,
        )

    @patch(
        "app.routers.ocr.firestore_service.get_machine_category_staff_analytics",
        new_callable=AsyncMock,
    )
    async def test_filters_can_be_omitted(self, mock_analytics):
        mock_analytics.return_value = {}

        result = await get_analytics(
            start_date=None,
            end_date=None,
            machine_category=None,
            machine_name=None,
            repair_staff=None,
            customer_type=None,
            repair_location_type=None,
            has_tokujiken=None,
            current_user={"uid": "test-user"},
        )

        self.assertEqual(result, {"results": {}})
        mock_analytics.assert_awaited_once()

    async def test_invalid_machine_category_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_analytics(
                start_date=None,
                end_date=None,
                machine_category="不明",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_invalid_customer_type_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_analytics(
                start_date=None,
                end_date=None,
                customer_type="不明",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_invalid_repair_location_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_analytics(
                start_date=None,
                end_date=None,
                repair_location_type="不明",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_invalid_date_format_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_analytics(
                start_date="2026/12/01",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_start_date_after_end_date_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_analytics(
                start_date="2026-12-31",
                end_date="2026-12-01",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
