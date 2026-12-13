import unittest

from app.services.ocr_normalizers import apply_all_normalizations


class TestTokujikenDetection(unittest.TestCase):

    def test_tokujiken_abbreviation(self):
        data = {"repair_summary": "エンジン点検・特自検実施"}
        result = apply_all_normalizations(data)
        self.assertTrue(result["has_tokujiken"])

    def test_tokutei_jishukenten(self):
        data = {"repair_summary": "特定自主点検を実施"}
        result = apply_all_normalizations(data)
        self.assertTrue(result["has_tokujiken"])

    def test_no_tokujiken(self):
        data = {"repair_summary": "エンジンオイル交換"}
        result = apply_all_normalizations(data)
        self.assertFalse(result["has_tokujiken"])

    def test_other_field_is_not_target(self):
        data = {
            "repair_summary": "エンジンオイル交換",
            "remarks": "特自検実施",
        }
        result = apply_all_normalizations(data)
        self.assertFalse(result["has_tokujiken"])


if __name__ == "__main__":
    unittest.main()
