import unittest
from unittest.mock import patch

from app.services.ocr_normalizers import apply_all_normalizations


class TestOfficeRuleIntegration(unittest.TestCase):

    @patch("app.services.ocr_normalizers.get_staff_offices")
    @patch("app.services.ocr_normalizers.get_staff_names")
    @patch("app.services.ocr_normalizers.lookup_machine_name")
    @patch("app.services.ocr_normalizers.lookup_machine_category")
    def test_missing_travel_time(self, mock_category, mock_machine, mock_names, mock_offices):
        mock_offices.return_value = {"テスト担当": "大和"}
        mock_names.return_value = ["テスト担当"]
        mock_machine.return_value = None
        mock_category.return_value = None

        data = {
            "repair_staff": "テスト担当",
            "site_name": "現場A",
            "travel_time": None,
            "work_time": "1:00",
            "customer": "架空顧客",
            "management_no": "TEST-001",
            "machine_name": "テスト機械",
            "repair_summary": "定期点検",
            "parts_list": [],
        }

        result = apply_all_normalizations(data)

        self.assertEqual(result["site_name"], "大和営業所")
        self.assertEqual(result["repair_location_type"], "on_site")
        self.assertIsNone(result["travel_time_minutes"])

    @patch("app.services.ocr_normalizers.get_staff_offices")
    @patch("app.services.ocr_normalizers.get_staff_names")
    @patch("app.services.ocr_normalizers.lookup_machine_name")
    @patch("app.services.ocr_normalizers.lookup_machine_category")
    def test_zero_travel_time(self, mock_category, mock_machine, mock_names, mock_offices):
        mock_offices.return_value = {"テスト担当": "町田"}
        mock_names.return_value = ["テスト担当"]
        mock_machine.return_value = None
        mock_category.return_value = None

        data = {
            "repair_staff": "テスト担当",
            "site_name": "現場B",
            "travel_time": "0M",
            "work_time": "1:30",
            "customer": "架空顧客",
            "management_no": "TEST-002",
            "machine_name": "テスト機械",
            "repair_summary": "一般修理",
            "parts_list": [],
        }

        result = apply_all_normalizations(data)

        self.assertEqual(result["travel_time_minutes"], 0)
        self.assertEqual(result["site_name"], "町田営業所")
        self.assertEqual(result["repair_location_type"], "on_site")

    @patch("app.services.ocr_normalizers.get_staff_offices")
    @patch("app.services.ocr_normalizers.get_staff_names")
    @patch("app.services.ocr_normalizers.lookup_machine_name")
    @patch("app.services.ocr_normalizers.lookup_machine_category")
    def test_nonzero_travel_time(self, mock_category, mock_machine, mock_names, mock_offices):
        mock_offices.return_value = {"テスト担当": "厚木"}
        mock_names.return_value = ["テスト担当"]
        mock_machine.return_value = None
        mock_category.return_value = None

        data = {
            "repair_staff": "テスト担当",
            "site_name": "現場C",
            "travel_time": "30M",
            "work_time": "2:00",
            "customer": "架空顧客",
            "management_no": "TEST-003",
            "machine_name": "テスト機械",
            "repair_summary": "一般修理",
            "parts_list": [],
        }

        result = apply_all_normalizations(data)

        self.assertEqual(result["travel_time_minutes"], 30)
        self.assertEqual(result["site_name"], "現場C")
        self.assertEqual(result["repair_location_type"], "dispatch")


if __name__ == "__main__":
    unittest.main()
