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
