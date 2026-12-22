import unittest
from unittest import mock
from unittest.mock import patch, MagicMock, AsyncMock

from google.cloud import firestore, storage, tasks_v2

with mock.patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     mock.patch.object(storage, "Client", return_value=MagicMock()), \
     mock.patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import get_detailed_analytics

from fastapi import HTTPException


class TestDetailedAnalyticsAPI(unittest.IsolatedAsyncioTestCase):

    @patch(
        "app.routers.ocr.firestore_service.get_detailed_analytics",
        new_callable=AsyncMock,
    )
    async def test_staff_filters_are_forwarded(self, mock_analytics):
        mock_analytics.return_value = {
            "aggregation_type": "staff",
            "report_count": 2,
            "work_time_minutes": 120,
            "travel_time_minutes": 30,
            "total_time_minutes": 150,
        }

        result = await get_detailed_analytics(
            aggregation_type="staff",
            start_date="2026-12-01",
            end_date="2026-12-31",
            customer="厚木リース機",
            machine_name="RX306",
            management_no="ABC",
            site_filter="大和",
            repair_staff="田中",
            current_user={"uid": "test-user"},
        )

        self.assertEqual(result["results"]["report_count"], 2)
        mock_analytics.assert_awaited_once_with(
            aggregation_type="staff",
            start_date="2026-12-01",
            end_date="2026-12-31",
            customer="厚木リース機",
            machine_name="RX306",
            management_no="ABC",
            site_filter="大和",
            repair_staff="田中",
            supplier=None,
        )

    @patch(
        "app.routers.ocr.firestore_service.get_detailed_analytics",
        new_callable=AsyncMock,
    )
    async def test_supplier_filters_are_forwarded(self, mock_analytics):
        mock_analytics.return_value = {
            "aggregation_type": "supplier",
            "report_count": 1,
            "part_row_count": 2,
            "amount_total": 3000,
            "uncalculable_part_row_count": 0,
        }

        result = await get_detailed_analytics(
            aggregation_type="supplier",
            supplier="日立建機",
            customer="先方機",
            site_filter="出張修理",
            current_user={"uid": "test-user"},
        )

        self.assertEqual(result["results"]["amount_total"], 3000)
        mock_analytics.assert_awaited_once_with(
            aggregation_type="supplier",
            start_date=None,
            end_date=None,
            customer="先方機",
            machine_name=None,
            management_no=None,
            site_filter="出張修理",
            repair_staff=None,
            supplier="日立建機",
        )

    async def test_invalid_aggregation_type_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="unknown",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_staff_requires_repair_staff(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="staff",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_supplier_requires_supplier(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="supplier",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_invalid_customer_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="staff",
                customer="不明",
                repair_staff="田中",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_invalid_site_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="staff",
                site_filter="不明",
                repair_staff="田中",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_invalid_date_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="staff",
                start_date="2026/12/01",
                repair_staff="田中",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)

    async def test_start_date_after_end_date_returns_400(self):
        with self.assertRaises(HTTPException) as context:
            await get_detailed_analytics(
                aggregation_type="staff",
                start_date="2026-12-31",
                end_date="2026-12-01",
                repair_staff="田中",
                current_user={"uid": "test-user"},
            )
        self.assertEqual(context.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
