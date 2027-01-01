import unittest

from app.schemas.ocr_schema import ExternalPartItem
from app.services.external_ocr_prompt import build_external_ocr_prompt


class TestExternalOCRPrompt(unittest.TestCase):

    def test_company_name_and_company_instruction_are_included(self):
        prompt = build_external_ocr_prompt({
            "name": "有限会社シンコー油圧",
            "ocr_prompt": "会社独自の読み取り指示",
        })

        self.assertIn("有限会社シンコー油圧", prompt)
        self.assertIn("会社独自の読み取り指示", prompt)
        self.assertIn("会社マスターとの照合によって確定済み", prompt)

    def test_all_billing_items_are_included(self):
        prompt = build_external_ocr_prompt({"name": "テスト会社"})

        for item in ("作業工賃", "出張料", "移動料", "高速代", "値引き"):
            with self.subTest(item=item):
                self.assertIn(item, prompt)

    def test_amount_must_not_be_calculated(self):
        prompt = build_external_ocr_prompt({"name": "テスト会社"})

        self.assertIn(
            "quantity × unit_priceを計算してamountを作らないでください。",
            prompt,
        )
        self.assertIn("「-」をゼロと解釈しないでください。", prompt)
        self.assertIn("amountはnullにしてください。", prompt)

    def test_schema_describes_printed_row_amount(self):
        amount_description = ExternalPartItem.model_fields["amount"].description
        unit_price_description = ExternalPartItem.model_fields["unit_price"].description

        self.assertIn("印字された", amount_description)
        self.assertIn("計算しない", amount_description)
        self.assertIn("印字された単価", unit_price_description)


if __name__ == "__main__":
    unittest.main()
