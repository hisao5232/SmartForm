import unittest
from unittest.mock import AsyncMock, MagicMock

from google.cloud import firestore

# テスト時は実際のFirestore認証を行わない
with unittest.mock.patch.object(firestore, "AsyncClient", return_value=MagicMock()):
    from app.services.firestore_service import firestore_service


class TestAnalytics(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.docs = [
            {"date": "2026-12-01", "machine_category": "重機", "repair_staff": "田中", "customer_type": "own_lease", "repair_location_type": "on_site", "has_tokujiken": True},
            {"date": "2026-12-02", "machine_category": "重機", "repair_staff": "田中", "customer_type": "client", "repair_location_type": "dispatch", "has_tokujiken": False},
            {"date": "2026-12-03", "machine_category": "重機", "repair_staff": "佐藤", "customer_type": "client", "repair_location_type": "on_site", "has_tokujiken": True},
            {"date": "2026-12-04", "machine_category": "小物", "repair_staff": "佐藤", "customer_type": "own_lease", "repair_location_type": "dispatch", "has_tokujiken": False},
            {"date": "2026-12-05", "machine_category": "車両", "repair_staff": "鈴木", "customer_type": "client", "repair_location_type": "on_site", "has_tokujiken": False},
        ]

    async def run_analytics(
        self,
        records,
        start_date=None,
        end_date=None,
        **filters,
    ):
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
            return await firestore_service.get_machine_category_staff_analytics(
                start_date=start_date,
                end_date=end_date,
                **filters,
            )
        finally:
            firestore_service.db = original_db

    async def test_category_and_staff_counts(self):
        result = await self.run_analytics(self.docs)

        self.assertEqual(result["重機"]["total"], 3)
        self.assertEqual(result["重機"]["staff"][0]["name"], "田中")
        self.assertEqual(result["重機"]["staff"][0]["count"], 2)
        self.assertEqual(result["重機"]["staff"][0]["percentage"], 66.7)
        self.assertEqual(result["小物"]["total"], 1)
        self.assertEqual(result["車両"]["total"], 1)

    async def test_date_range_filter(self):
        result = await self.run_analytics(
            self.docs,
            start_date="2026-12-02",
            end_date="2026-12-04",
        )

        self.assertEqual(result["重機"]["total"], 2)
        self.assertEqual(result["小物"]["total"], 1)
        self.assertEqual(result["車両"]["total"], 0)

    async def test_empty_data(self):
        result = await self.run_analytics([])

        for category in ["重機", "小物", "車両"]:
            self.assertEqual(result[category]["total"], 0)
            self.assertEqual(result[category]["staff"], [])

    async def test_missing_staff_and_unknown_category_are_skipped(self):
        records = self.docs + [
            {"date": "2026-12-06", "machine_category": "重機"},
            {"date": "2026-12-06", "machine_category": "その他", "repair_staff": "山田"},
        ]

        result = await self.run_analytics(records)

        self.assertEqual(result["重機"]["total"], 3)
        self.assertEqual(result["重機"]["total"], sum(
            item["count"] for item in result["重機"]["staff"]
        ))


    async def test_machine_category_filter(self):
        result = await self.run_analytics(
            self.docs,
            machine_category="重機",
        )

        self.assertEqual(result["重機"]["total"], 3)
        self.assertEqual(result["小物"]["total"], 0)
        self.assertEqual(result["車両"]["total"], 0)

    async def test_machine_name_partial_match(self):
        records = [
            {"date": "2026-12-01", "machine_category": "重機", "repair_staff": "田中", "machine_name": "RX306"},
            {"date": "2026-12-02", "machine_category": "重機", "repair_staff": "田中", "machine_name": "RX306-2"},
            {"date": "2026-12-03", "machine_category": "重機", "repair_staff": "佐藤", "machine_name": "RX203"},
            {"date": "2026-12-04", "machine_category": "車両", "repair_staff": "鈴木", "machine_name": "トラック"},
        ]

        result = await self.run_analytics(records, machine_name="RX306")

        self.assertEqual(result["重機"]["total"], 2)
        self.assertEqual(result["小物"]["total"], 0)
        self.assertEqual(result["車両"]["total"], 0)

    async def test_machine_name_filter_is_case_insensitive(self):
        records = [
            {"date": "2026-12-01", "machine_category": "重機", "repair_staff": "田中", "machine_name": "RX306"},
            {"date": "2026-12-02", "machine_category": "重機", "repair_staff": "佐藤", "machine_name": "RX203"},
        ]

        result = await self.run_analytics(records, machine_name="rx306")

        self.assertEqual(result["重機"]["total"], 1)
        self.assertEqual(result["小物"]["total"], 0)
        self.assertEqual(result["車両"]["total"], 0)

    async def test_repair_staff_filter(self):
        result = await self.run_analytics(
            self.docs,
            repair_staff="田中",
        )

        self.assertEqual(result["重機"]["total"], 2)
        self.assertEqual(result["小物"]["total"], 0)
        self.assertEqual(result["車両"]["total"], 0)


    async def test_customer_type_filter(self):
        result = await self.run_analytics(
            self.docs,
            customer_type="own_lease",
        )

        self.assertEqual(result["重機"]["total"], 1)
        self.assertEqual(result["小物"]["total"], 1)
        self.assertEqual(result["車両"]["total"], 0)

    async def test_repair_location_type_filter(self):
        result = await self.run_analytics(
            self.docs,
            repair_location_type="dispatch",
        )

        self.assertEqual(result["重機"]["total"], 1)
        self.assertEqual(result["小物"]["total"], 1)
        self.assertEqual(result["車両"]["total"], 0)

    async def test_tokujiken_filter(self):
        result = await self.run_analytics(
            self.docs,
            has_tokujiken=True,
        )

        self.assertEqual(result["重機"]["total"], 2)
        self.assertEqual(result["小物"]["total"], 0)
        self.assertEqual(result["車両"]["total"], 0)


    async def test_multiple_filters_combined(self):
        result = await self.run_analytics(
            self.docs,
            machine_category="重機",
            customer_type="client",
            repair_location_type="on_site",
            has_tokujiken=True,
        )

        self.assertEqual(result["重機"]["total"], 1)
        self.assertEqual(result["重機"]["staff"][0]["name"], "佐藤")
        self.assertEqual(result["小物"]["total"], 0)
        self.assertEqual(result["車両"]["total"], 0)


    async def test_display_item_breakdown(self):
        records = [
            {
                "date": "2026-12-01",
                "machine_category": "重機",
                "repair_staff": "田中",
                "customer_type": "own_lease",
                "customer": "厚木リース機",
                "machine_name": "RX306",
                "repair_location_type": "on_site",
            },
            {
                "date": "2026-12-02",
                "machine_category": "重機",
                "repair_staff": "田中",
                "customer_type": "client",
                "customer": "株式会社A",
                "machine_name": "RX203",
                "repair_location_type": "dispatch",
            },
            {
                "date": "2026-12-03",
                "machine_category": "小物",
                "repair_staff": "佐藤",
                "customer_type": "own_lease",
                "customer": "相模原リース機",
                "machine_name": "RX306",
                "repair_location_type": "on_site",
            },
            {
                "date": "2026-12-04",
                "machine_category": "車両",
                "customer_type": "client",
                "customer": "株式会社B",
                "machine_name": "トラック",
            },
        ]

        result = await self.run_analytics(records)
        breakdown = result["breakdown"]

        customer_counts = {
            item["name"]: item["count"]
            for item in breakdown["customer"]["items"]
        }
        self.assertEqual(customer_counts, {
            "先方機": 2,
            "厚木リース機": 1,
            "相模原リース機": 1,
        })

        machine_counts = {
            item["name"]: item["count"]
            for item in breakdown["machine_name"]["items"]
        }
        self.assertEqual(machine_counts, {
            "RX306": 2,
            "RX203": 1,
            "トラック": 1,
        })

        staff_counts = {
            item["name"]: item["count"]
            for item in breakdown["repair_staff"]["items"]
        }
        self.assertEqual(staff_counts, {
            "田中": 2,
            "佐藤": 1,
            "未設定": 1,
        })

        location_counts = {
            item["name"]: item["count"]
            for item in breakdown["repair_location_type"]["items"]
        }
        self.assertEqual(location_counts, {
            "通常修理": 2,
            "出張修理": 1,
            "未設定": 1,
        })

        self.assertEqual(breakdown["customer"]["total"], 4)


    async def test_breakdown_percentages(self):
        records = [
            {
                "date": "2026-12-01",
                "machine_category": "重機",
                "repair_staff": "田中",
                "customer_type": "client",
                "machine_name": "RX306",
                "repair_location_type": "on_site",
            },
            {
                "date": "2026-12-02",
                "machine_category": "重機",
                "repair_staff": "佐藤",
                "customer_type": "client",
                "machine_name": "RX306",
                "repair_location_type": "dispatch",
            },
            {
                "date": "2026-12-03",
                "machine_category": "重機",
                "repair_staff": "田中",
                "customer_type": "own_lease",
                "customer": "厚木リース機",
                "machine_name": "RX203",
                "repair_location_type": "on_site",
            },
            {
                "date": "2026-12-04",
                "machine_category": "重機",
                "repair_staff": "佐藤",
                "customer_type": "own_lease",
                "customer": "相模原リース機",
                "machine_name": "RX203",
                "repair_location_type": "dispatch",
            },
        ]

        result = await self.run_analytics(records)
        breakdown = result["breakdown"]

        for field in [
            "customer",
            "machine_name",
            "repair_staff",
            "repair_location_type",
        ]:
            percentages = [
                item["percentage"]
                for item in breakdown[field]["items"]
            ]
            self.assertAlmostEqual(sum(percentages), 100.0)

    async def test_unknown_lease_customer_is_unset(self):
        records = [
            {
                "date": "2026-12-01",
                "machine_category": "重機",
                "repair_staff": "田中",
                "customer_type": "own_lease",
                "customer": "未登録リース拠点",
            },
        ]

        result = await self.run_analytics(records)
        items = result["breakdown"]["customer"]["items"]

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["name"], "未設定")
        self.assertEqual(items[0]["count"], 1)
        self.assertEqual(items[0]["percentage"], 100.0)

    async def test_breakdown_respects_machine_category_filter(self):
        result = await self.run_analytics(
            self.docs,
            machine_category="重機",
        )

        breakdown = result["breakdown"]

        self.assertEqual(breakdown["customer"]["total"], 3)
        self.assertEqual(breakdown["machine_name"]["total"], 3)
        self.assertEqual(breakdown["repair_staff"]["total"], 3)
        self.assertEqual(breakdown["repair_location_type"]["total"], 3)


    async def test_monthly_report_counts_include_zero_months(self):
        records = [
            {
                "date": "2026-12-01",
                "machine_category": "重機",
                "repair_staff": "田中",
            },
            {
                "date": "2027-02-15",
                "machine_category": "重機",
            },
        ]

        result = await self.run_analytics(
            records,
            start_date="2026-12-01",
            end_date="2027-02-28",
        )

        self.assertEqual(
            result["monthly_reports"],
            [
                {"month": "2026-12", "count": 1},
                {"month": "2027-01", "count": 0},
                {"month": "2027-02", "count": 1},
            ],
        )

    async def test_monthly_report_counts_respect_filters(self):
        records = [
            {
                "date": "2026-12-01",
                "machine_category": "重機",
                "repair_staff": "田中",
            },
            {
                "date": "2026-12-02",
                "machine_category": "小物",
                "repair_staff": "佐藤",
            },
            {
                "date": "2027-01-05",
                "machine_category": "重機",
                "repair_staff": "田中",
            },
        ]

        result = await self.run_analytics(
            records,
            machine_category="重機",
        )

        self.assertEqual(
            result["monthly_reports"],
            [
                {"month": "2026-12", "count": 1},
                {"month": "2027-01", "count": 1},
            ],
        )


if __name__ == "__main__":
    unittest.main()
