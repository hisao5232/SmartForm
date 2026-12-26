"""
Gemini APIを使ったOCR解析サービス。
スキーマ定義は app/schemas/ocr_schema.py、
正規化・クリーニング処理は app/services/ocr_normalizers.py、
プロンプト文言は app/services/ocr_prompt.py にそれぞれ分割している。
このファイルはGemini呼び出しと全体の流れの制御のみを担う。
"""

import logging
import json
from google import genai
import httpx
from google.genai import types
from google.genai import errors as genai_errors
from app.config import settings
from app.exceptions import PermanentError, TransientError
from app.schemas.ocr_schema import OCRReportResponse, ExternalOCRResponse, PageClassificationResponse
from app.services.ocr_prompt import build_ocr_prompt
from app.services.external_ocr_prompt import build_external_ocr_prompt
from app.services.page_classification_prompt import build_page_classification_prompt
from app.services.ocr_normalizers import apply_all_normalizations


class GeminiService:
    def __init__(self):
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY)
        self.model_name = "gemini-3.5-flash-lite"

    async def classify_pages(self, pdf_bytes: bytes) -> dict:
        """
        PDFの全ページを帳票種類ごとに分類する。
        """
        prompt = build_page_classification_prompt()
        pdf_part = types.Part.from_bytes(
            data=pdf_bytes,
            mime_type="application/pdf"
        )

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=[pdf_part, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PageClassificationResponse,
                    temperature=0.1
                )
            )
        except genai_errors.ClientError as e:
            if e.code == 429:
                raise TransientError(
                    f"レート制限に達しました (code={e.code}): {e.message}"
                ) from e
            raise PermanentError(
                f"Geminiへのリクエストが拒否されました (code={e.code}): {e.message}"
            ) from e
        except genai_errors.ServerError as e:
            raise TransientError(
                f"Gemini側で一時的なエラーが発生しました (code={e.code}): {e.message}"
            ) from e
        except (TimeoutError, ConnectionError, httpx.TransportError) as e:
            raise TransientError(f"接続エラー: {e}") from e

        try:
            result = json.loads(response.text)
        except (json.JSONDecodeError, AttributeError) as e:
            raise PermanentError(
                f"ページ分類の応答をJSONとして解釈できませんでした: {e}"
            ) from e

        if not isinstance(result, dict) or not isinstance(result.get("pages"), list):
            raise PermanentError("ページ分類の応答形式が不正です")

        return result

    async def transcribe_external_pdf(self, pdf_bytes: bytes, company: dict) -> dict:
        """
        外部会社の帳票を会社別プロンプトでOCR解析する。
        """
        prompt = build_external_ocr_prompt(company)
        pdf_part = types.Part.from_bytes(
            data=pdf_bytes,
            mime_type="application/pdf"
        )

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=[pdf_part, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExternalOCRResponse,
                    temperature=0.1
                )
            )
        except genai_errors.ClientError as e:
            if e.code == 429:
                raise TransientError(
                    f"レート制限に達しました (code={e.code}): {e.message}"
                ) from e
            raise PermanentError(
                f"Geminiへのリクエストが拒否されました (code={e.code}): {e.message}"
            ) from e
        except genai_errors.ServerError as e:
            raise TransientError(
                f"Gemini側で一時的なエラーが発生しました (code={e.code}): {e.message}"
            ) from e
        except (TimeoutError, ConnectionError, httpx.TransportError) as e:
            raise TransientError(f"接続エラー: {e}") from e

        try:
            result = json.loads(response.text)
        except (json.JSONDecodeError, AttributeError) as e:
            raise PermanentError(
                f"Geminiの応答をJSONとして解釈できませんでした: {e}"
            ) from e

        if not isinstance(result, dict):
            raise PermanentError(
                "Geminiの外部帳票OCR応答形式が不正です"
            )

        extracted = result.get("extracted_data")
        if not isinstance(extracted, dict):
            raise PermanentError(
                "Geminiの外部帳票OCR応答にextracted_dataがありません"
            )

        extracted["external_company_name"] = company.get("name")
        result["extracted_data"] = extracted

        return result

    async def transcribe_pdf(self, pdf_bytes: bytes) -> dict:
        """
        PDFのバイナリデータを受け取り、指示に従ったJSON構造データ（dict）を返す
        """
        prompt = build_ocr_prompt()
        pdf_part = types.Part.from_bytes(
            data=pdf_bytes,
            mime_type="application/pdf"
        )

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=[pdf_part, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=OCRReportResponse,
                    temperature=0.1
                )
            )
        except genai_errors.ClientError as e:
            if e.code == 429:
                raise TransientError(f"レート制限に達しました (code={e.code}): {e.message}") from e
            raise PermanentError(f"Geminiへのリクエストが拒否されました (code={e.code}): {e.message}") from e
        except genai_errors.ServerError as e:
            raise TransientError(f"Gemini側で一時的なエラーが発生しました (code={e.code}): {e.message}") from e
        except (TimeoutError, ConnectionError, httpx.TransportError) as e:
            raise TransientError(f"接続エラー: {e}") from e

        try:
            result = json.loads(response.text)
            # どのページを対象にしたか／読み飛ばしたかをログに残す（誤判定の調査用）
            logging.info(f"OCR page classification: {result.get('pages')}")
        except (json.JSONDecodeError, AttributeError) as e:
            raise PermanentError(f"Geminiの応答をJSONとして解釈できませんでした: {e}") from e

        # Geminiの出力に頼らず、Python側の正規化・クリーニングで確定させる
        extracted = result.get("extracted_data", {})
        result["extracted_data"] = apply_all_normalizations(extracted)

        return result


gemini_service = GeminiService()
