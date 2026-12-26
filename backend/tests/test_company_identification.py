import json
import unittest
from unittest.mock import AsyncMock, patch, MagicMock

from google.genai import errors as genai_errors

from app.exceptions import PermanentError, TransientError
from app.services.gemini_service import GeminiService


class TestCompanyIdentification(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.service = GeminiService()

    async def _identify(self, data):
        response = MagicMock()
        response.text = json.dumps(data)

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=response,
        ):
            return await self.service.identify_company(b"dummy")

    async def test_external_document_success(self):
        result = await self._identify({
            "document_type": "external_document",
            "company_name": "有限会社ナカムラタイヤ",
        })

        self.assertEqual(result, {
            "document_type": "external_document",
            "company_name": "有限会社ナカムラタイヤ",
        })

    async def test_internal_report_company_name_is_none(self):
        result = await self._identify({
            "document_type": "internal_report",
            "company_name": "誤った会社名",
        })

        self.assertEqual(result, {
            "document_type": "internal_report",
            "company_name": None,
        })

    async def test_unreadable_company_returns_none(self):
        result = await self._identify({
            "document_type": "external_document",
            "company_name": None,
        })

        self.assertEqual(result, {
            "document_type": "external_document",
            "company_name": None,
        })

    async def test_invalid_document_type_becomes_unknown(self):
        result = await self._identify({
            "document_type": "invalid_type",
            "company_name": "有限会社ナカムラタイヤ",
        })

        self.assertEqual(result, {
            "document_type": "unknown",
            "company_name": None,
        })

    async def test_429_is_transient_error(self):
        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=genai_errors.ClientError(
                429, {"error": {"message": "rate limit"}}
            ),
        ):
            with self.assertRaises(TransientError):
                await self.service.identify_company(b"dummy")

    async def test_401_is_permanent_error(self):
        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=genai_errors.ClientError(
                401, {"error": {"message": "unauthorized"}}
            ),
        ):
            with self.assertRaises(PermanentError):
                await self.service.identify_company(b"dummy")


if __name__ == "__main__":
    unittest.main()
