import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from google.cloud import firestore

with patch.object(firestore, "AsyncClient", return_value=MagicMock()):
    from app.services.firestore_service import firestore_service


class TestDetailedAnalytics(unittest.IsolatedAsyncioTestCase):

    async def run_analytics(self, records, aggregation_type, **filters):
        mock_docs = []
        for record in records:
            doc = MagicMock()
            doc.to_dict.return_value = {
                "status": "completed",
                "extracted_data": record,
            }
            mock_docs.append(doc)

        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.get = AsyncMock(return_value=mock_docs)

        mock_db = MagicMock()
        mock_db.collection.return_value = mock_query

        original_db = firestore_service.db
        firestore_service.db = mock_db
        try:
            return await firestore_service.get_detailed_analytics(
                aggregation_type=aggregation_type,
                **filters,
            )
        finally:
            firestore_service.db = original_db

    async def test_staff_time_totals(self):
        records = [
            {
                "date": "2026-12-01",
                "repair_staff": "田中",
                "work_time_minutes": 120,
                "travel_time_minutes": 30,
            },
            {
                "date": "2026-12-02",
                "repair_staff": "田中",
                "work_time_minutes": 90,
                "travel_time_minutes": 60,
            },
            {
                "date": "2026-12-03",
                "repair_staff": "佐藤",
                "work_time_minutes": 300,
                "travel_time_minutes": 100,
            },
        ]

        result = await self.run_analytics(
            records,
            "staff",
            repair_staff="田中",
        )

        self.assertEqual(result["report_count"], 2)
        self.assertEqual(result["work_time_minutes"], 210)
        self.assertEqual(result["travel_time_minutes"], 90)
        self.assertEqual(result["total_time_minutes"], 300)

    async def test_common_filters(self):
        records = [
            {
                "date": "2026-12-10",
                "customer": "厚木リース機",
                "customer_type": "own_lease",
                "machine_name": "RX306",
                "management_no": "ABC-123",
                "site_name": "大和営業所",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
            {
                "date": "2026-12-10",
                "customer": "相模原リース機",
                "customer_type": "own_lease",
                "machine_name": "RX306",
                "management_no": "ABC-123",
                "site_name": "大和営業所",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
            {
                "date": "2026-12-10",
                "customer": "厚木リース機",
                "customer_type": "own_lease",
                "machine_name": "RX203",
                "management_no": "ABC-123",
                "site_name": "大和営業所",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
        ]

        result = await self.run_analytics(
            records,
            "staff",
            start_date="2026-12-01",
            end_date="2026-12-31",
            customer="厚木リース機",
            machine_name="rx306",
            management_no="abc",
            site_filter="大和",
            repair_staff="田中",
        )

        self.assertEqual(result["report_count"], 1)
        self.assertEqual(result["work_time_minutes"], 60)

    async def test_client_customer_filter(self):
        records = [
            {
                "date": "2026-12-01",
                "customer_type": "client",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
            {
                "date": "2026-12-02",
                "customer_type": "own_lease",
                "customer": "厚木リース機",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
        ]

        result = await self.run_analytics(
            records,
            "staff",
            customer="先方機",
            repair_staff="田中",
        )

        self.assertEqual(result["report_count"], 1)

    async def test_dispatch_site_filter(self):
        records = [
            {
                "date": "2026-12-01",
                "repair_location_type": "dispatch",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
            {
                "date": "2026-12-02",
                "repair_location_type": "on_site",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
        ]

        result = await self.run_analytics(
            records,
            "staff",
            site_filter="出張修理",
            repair_staff="田中",
        )

        self.assertEqual(result["report_count"], 1)

    async def test_staff_extended_analytics(self):
        records = [
            {
                "date": "2026-12-01",
                "repair_staff": "田中",
                "customer_type": "own_lease",
                "work_time_minutes": 120,
                "travel_time_minutes": 30,
                "machine_category": "重機",
            },
            {
                "date": "2026-12-02",
                "repair_staff": "田中",
                "customer_type": "client",
                "work_time_minutes": 90,
                "travel_time_minutes": 15,
                "machine_category": "重機",
            },
            {
                "date": "2026-12-03",
                "repair_staff": "田中",
                "customer_type": "own_lease",
                "work_time_minutes": 60,
                "travel_time_minutes": 0,
                "machine_category": "小物",
            },
            {
                "date": "2026-12-04",
                "repair_staff": "田中",
                "customer_type": "client",
                "work_time_minutes": 45,
                "travel_time_minutes": None,
                "machine_category": "車両",
            },
            {
                "date": "2026-12-05",
                "repair_staff": "佐藤",
                "customer_type": "own_lease",
                "work_time_minutes": 300,
                "travel_time_minutes": 100,
                "machine_category": "重機",
            },
        ]

        result = await self.run_analytics(
            records,
            "staff",
            repair_staff="田中",
        )

        self.assertEqual(result["report_count"], 4)
        self.assertEqual(result["work_time_minutes"], 315)
        self.assertEqual(result["own_lease_work_time_minutes"], 180)
        self.assertEqual(result["client_work_time_minutes"], 135)
        self.assertEqual(result["travel_time_minutes"], 45)
        self.assertEqual(result["indirect_travel_report_count"], 2)
        self.assertEqual(
            result["machine_category_breakdown"],
            {"重機": 2, "小物": 1, "車両": 1},
        )
        self.assertEqual(result["total_time_minutes"], 360)

    async def test_supplier_totals_and_report_count(self):
        records = [
            {
                "date": "2026-12-01",
                "parts_list": [
                    {
                        "supplier": "日立建機",
                        "purchase_amount": "1,000",
                        "quantity": "2",
                    },
                    {
                        "supplier": "日立建機サービス",
                        "purchase_amount": "500",
                        "quantity": "3",
                    },
                    {
                        "supplier": "コベルコ",
                        "purchase_amount": "900",
                        "quantity": "1",
                    },
                ],
            },
            {
                "date": "2026-12-02",
                "parts_list": [
                    {
                        "supplier": "日立建機",
                        "purchase_amount": "2,000",
                        "quantity": "1",
                    },
                ],
            },
        ]

        result = await self.run_analytics(
            records,
            "supplier",
            supplier="日立建機",
        )

        self.assertEqual(result["report_count"], 2)
        self.assertEqual(result["part_row_count"], 3)
        self.assertEqual(result["amount_total"], 5500)
        self.assertEqual(result["uncalculable_part_row_count"], 0)

    async def test_uncalculable_supplier_parts(self):
        records = [
            {
                "date": "2026-12-01",
                "parts_list": [
                    {
                        "supplier": "日立建機",
                        "purchase_amount": "1,000",
                        "quantity": "2",
                    },
                    {
                        "supplier": "日立建機",
                        "purchase_amount": "不明",
                        "quantity": "1",
                    },
                    {
                        "supplier": "日立建機",
                        "purchase_amount": "500",
                        "quantity": None,
                    },
                ],
            },
        ]

        result = await self.run_analytics(
            records,
            "supplier",
            supplier="日立建機",
        )

        self.assertEqual(result["report_count"], 1)
        self.assertEqual(result["part_row_count"], 3)
        self.assertEqual(result["amount_total"], 2000)
        self.assertEqual(result["uncalculable_part_row_count"], 2)

    async def test_date_range_filter(self):
        records = [
            {
                "date": "2026-12-01",
                "repair_staff": "田中",
                "work_time_minutes": 60,
            },
            {
                "date": "2026-12-15",
                "repair_staff": "田中",
                "work_time_minutes": 120,
            },
            {
                "date": "2027-01-01",
                "repair_staff": "田中",
                "work_time_minutes": 180,
            },
        ]

        result = await self.run_analytics(
            records,
            "staff",
            start_date="2026-12-10",
            end_date="2026-12-31",
            repair_staff="田中",
        )

        self.assertEqual(result["report_count"], 1)
        self.assertEqual(result["work_time_minutes"], 120)


    async def test_supplier_names_and_top_parts_pagination(self):
        parts = []
        for index in range(15):
            parts.append({
                "supplier": "日立建機" if index % 2 == 0 else "日立建機サービス",
                "part_name": f"部品{index + 1}",
                "part_no": f"PN-{index + 1:03}",
                "purchase_amount": str((index + 1) * 100),
                "quantity": "2",
            })

        records = [{
            "date": "2026-12-20",
            "machine_name": "RX306",
            "management_no": "ABC-123",
            "customer_type": "own_lease",
            "parts_list": parts,
        }]

        first_page = await self.run_analytics(
            records, "supplier",
            supplier="日立建機",
            parts_offset=0,
            parts_limit=10,
        )
        second_page = await self.run_analytics(
            records, "supplier",
            supplier="日立建機",
            parts_offset=10,
            parts_limit=10,
        )

        self.assertEqual(
            first_page["supplier_names"],
            ["日立建機", "日立建機サービス"],
        )
        self.assertEqual(len(first_page["top_parts"]), 10)
        self.assertEqual(first_page["top_parts"][0]["purchase_amount"], 1500)
        self.assertEqual(first_page["top_parts"][0]["part_name"], "部品15")
        self.assertEqual(first_page["top_parts"][0]["date"], "2026-12-20")
        self.assertEqual(first_page["top_parts"][0]["machine_name"], "RX306")
        self.assertEqual(first_page["top_parts"][0]["management_no"], "ABC-123")
        self.assertEqual(first_page["top_parts"][0]["customer_type"], "own_lease")
        self.assertEqual(first_page["top_parts"][0]["part_no"], "PN-015")
        self.assertTrue(first_page["has_more_parts"])
        self.assertEqual(len(second_page["top_parts"]), 5)
        self.assertFalse(second_page["has_more_parts"])


if __name__ == "__main__":
    unittest.main()
