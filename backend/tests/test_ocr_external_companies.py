import unittest
from unittest.mock import patch, MagicMock

from google.cloud import firestore, storage, tasks_v2

# Google Cloudクライアントの初期化を回避
with patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     patch.object(storage, "Client", return_value=MagicMock()), \
     patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import get_external_company_list

from fastapi import HTTPException


class TestExternalCompanyList(unittest.IsolatedAsyncioTestCase):

    @patch("app.routers.ocr.get_external_companies")
    async def test_returns_sorted_public_company_fields(self, mock_companies):
        mock_companies.return_value = (
            {
                "id": "company_b",
                "name": "株式会社ビー",
                "aliases": ("ビー",),
                "ocr_prompt": "internal prompt B",
            },
            {
                "id": "company_a",
                "name": "株式会社エー",
                "aliases": ("エー",),
                "ocr_prompt": "internal prompt A",
            },
        )

        result = await get_external_company_list(
            current_user={"uid": "test-user"}
        )

        self.assertEqual(
            result,
            {
                "companies": [
                    {"id": "company_a", "name": "株式会社エー"},
                    {"id": "company_b", "name": "株式会社ビー"},
                ]
            },
        )

    @patch("app.routers.ocr.get_external_companies")
    async def test_master_error_returns_500(self, mock_companies):
        mock_companies.side_effect = RuntimeError("master error")

        with self.assertRaises(HTTPException) as context:
            await get_external_company_list(
                current_user={"uid": "test-user"}
            )

        self.assertEqual(context.exception.status_code, 500)


if __name__ == "__main__":
    unittest.main()
