import unittest
from unittest.mock import patch

from app.services.ocr_normalizers import apply_staff_office_rule


class TestStaffOfficeRule(unittest.TestCase):

    @patch("app.services.ocr_normalizers.get_staff_offices")
    def test_missing_travel_time_fixes_office(self, mock_offices):
        mock_offices.return_value = {"テスト担当": "大和"}
        data = {
            "repair_staff": "テスト担当",
            "site_name": "現場A",
            "repair_location_type": "dispatch",
            "travel_time_minutes": None,
        }

        result = apply_staff_office_rule(data)

        self.assertEqual(result["site_name"], "大和営業所")
        self.assertEqual(result["repair_location_type"], "on_site")

    @patch("app.services.ocr_normalizers.get_staff_offices")
    def test_zero_travel_time_fixes_office(self, mock_offices):
        mock_offices.return_value = {"テスト担当": "大和"}
        data = {
            "repair_staff": "テスト担当",
            "site_name": "現場A",
            "repair_location_type": "dispatch",
            "travel_time_minutes": 0,
        }

        result = apply_staff_office_rule(data)

        self.assertEqual(result["site_name"], "大和営業所")
        self.assertEqual(result["repair_location_type"], "on_site")

    @patch("app.services.ocr_normalizers.get_staff_offices")
    def test_nonzero_travel_time_keeps_original_site(self, mock_offices):
        mock_offices.return_value = {"テスト担当": "大和"}
        data = {
            "repair_staff": "テスト担当",
            "site_name": "現場A",
            "repair_location_type": "dispatch",
            "travel_time_minutes": 30,
        }

        result = apply_staff_office_rule(data)

        self.assertEqual(result["site_name"], "現場A")
        self.assertEqual(result["repair_location_type"], "dispatch")


if __name__ == "__main__":
    unittest.main()
