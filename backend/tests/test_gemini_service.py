import unittest
from unittest.mock import AsyncMock, patch

from google.genai import errors as genai_errors

from app.exceptions import PermanentError, TransientError
from app.services.gemini_service import GeminiService


class TestGeminiErrorClassification(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.service = GeminiService()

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
                await self.service.transcribe_pdf(b"dummy")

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
                await self.service.transcribe_pdf(b"dummy")

    async def test_500_is_transient_error(self):
        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=genai_errors.ServerError(
                500, {"error": {"message": "server error"}}
            ),
        ):
            with self.assertRaises(TransientError):
                await self.service.transcribe_pdf(b"dummy")

    async def test_httpx_transport_error_is_transient(self):
        import httpx

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=httpx.ConnectError("connection failed"),
        ):
            with self.assertRaises(TransientError):
                await self.service.transcribe_pdf(b"dummy")

if __name__ == "__main__":
    unittest.main()


class TestExternalOCR(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.service = GeminiService()
        self.company = {
            "id": "test_company",
            "name": "有限会社テスト商会",
            "ocr_prompt": "部品明細を正確に読み取る",
        }

    async def test_external_ocr_success(self):
        import json
        from types import SimpleNamespace

        response_data = {
            "raw_text": "有限会社テスト商会",
            "extracted_data": {
                "date": "2026-12-25",
                "parts_list": [],
                "total_amount": "11000",
            },
        }

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(text=json.dumps(response_data)),
        ):
            result = await self.service.transcribe_external_pdf(
                b"dummy", self.company
            )

        self.assertEqual(
            result["extracted_data"]["external_company_name"],
            "有限会社テスト商会",
        )
        self.assertEqual(
            result["extracted_data"]["total_amount"],
            "11000",
        )

    async def test_external_ocr_rejects_non_dict_response(self):
        from types import SimpleNamespace

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(text='["invalid"]'),
        ):
            with self.assertRaises(PermanentError):
                await self.service.transcribe_external_pdf(
                    b"dummy", self.company
                )

    async def test_external_ocr_rejects_invalid_extracted_data(self):
        import json
        from types import SimpleNamespace

        response_data = {
            "raw_text": "テスト",
            "extracted_data": "invalid",
        }

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(text=json.dumps(response_data)),
        ):
            with self.assertRaises(PermanentError):
                await self.service.transcribe_external_pdf(
                    b"dummy", self.company
                )

    async def test_external_ocr_429_is_transient(self):
        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=genai_errors.ClientError(
                429, {"error": {"message": "rate limit"}}
            ),
        ):
            with self.assertRaises(TransientError):
                await self.service.transcribe_external_pdf(
                    b"dummy", self.company
                )

    async def test_external_ocr_401_is_permanent(self):
        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=genai_errors.ClientError(
                401, {"error": {"message": "unauthorized"}}
            ),
        ):
            with self.assertRaises(PermanentError):
                await self.service.transcribe_external_pdf(
                    b"dummy", self.company
                )


class TestPageClassification(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.service = GeminiService()

    async def test_classify_pages_success(self):
        import json
        from types import SimpleNamespace

        response_data = {
            "pages": [
                {
                    "page_number": 1,
                    "document_type": "internal_report",
                    "title": "修理報告書",
                    "issuer_company_name": None,
                },
                {
                    "page_number": 2,
                    "document_type": "repair_receipt",
                    "title": "修理受品書",
                    "issuer_company_name": None,
                },
            ]
        }

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(text=json.dumps(response_data)),
        ):
            result = await self.service.classify_pages(b"dummy")

        self.assertEqual(result, response_data)

    async def test_classify_pages_429_is_transient_error(self):
        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=genai_errors.ClientError(
                429, {"error": {"message": "rate limit"}}
            ),
        ):
            with self.assertRaises(TransientError):
                await self.service.classify_pages(b"dummy")

    async def test_classify_pages_invalid_json_is_permanent_error(self):
        from types import SimpleNamespace

        with patch.object(
            self.service.client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(text="invalid json"),
        ):
            with self.assertRaises(PermanentError):
                await self.service.classify_pages(b"dummy")
