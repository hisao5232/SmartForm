from unittest.mock import AsyncMock, patch

import pytest

with patch("google.cloud.firestore.AsyncClient"), \
     patch("google.cloud.storage.Client"), \
     patch("google.cloud.tasks_v2.CloudTasksClient"):
    from app.routers import ocr


@pytest.mark.asyncio
async def test_internal_report_uses_existing_ocr():
    payload = ocr.TaskPayload(
        gcs_uri="gs://test-bucket/test.pdf",
        filename="test.pdf",
        task_id="test-task",
    )

    with patch.object(
        ocr.firestore_service, "get_task_document",
        new_callable=AsyncMock, return_value=None
    ), patch.object(
        ocr.firestore_service, "update_upload_status",
        new_callable=AsyncMock
    ), patch.object(
        ocr.firestore_service, "save_transcription",
        new_callable=AsyncMock, return_value="test-task"
    ) as save_transcription, patch.object(
        ocr.gcs_service, "download_bytes",
        new_callable=AsyncMock, return_value=b"dummy"
    ), patch.object(
        ocr.gcs_service, "delete_file",
        new_callable=AsyncMock
    ), patch.object(
        ocr.gemini_service, "identify_company",
        new_callable=AsyncMock,
        return_value={
            "document_type": "internal_report",
            "company_name": None,
        }
    ), patch.object(
        ocr.gemini_service, "transcribe_pdf",
        new_callable=AsyncMock,
        return_value={
            "raw_text": "社内報告書",
            "extracted_data": {},
        }
    ) as transcribe_pdf, patch.object(
        ocr.gemini_service, "transcribe_external_pdf",
        new_callable=AsyncMock
    ) as transcribe_external_pdf:

        result = await ocr.process_ocr_task(
            payload, task_claims={}, retry_count=0
        )

    assert result["status"] == "success"
    transcribe_pdf.assert_awaited_once_with(b"dummy")
    transcribe_external_pdf.assert_not_awaited()
    save_transcription.assert_awaited_once()
    assert save_transcription.await_args.kwargs["metadata"] == {
        "document_type": "internal_report"
    }


@pytest.mark.asyncio
async def test_external_document_uses_company_specific_ocr():
    payload = ocr.TaskPayload(
        gcs_uri="gs://test-bucket/external.pdf",
        filename="external.pdf",
        task_id="external-task",
    )
    company = {
        "id": "vendor_001",
        "name": "株式会社テスト商会",
        "aliases": (),
        "ocr_prompt": "テスト用指示",
    }

    with patch.object(
        ocr.firestore_service, "get_task_document",
        new_callable=AsyncMock, return_value=None
    ), patch.object(
        ocr.firestore_service, "update_upload_status",
        new_callable=AsyncMock
    ), patch.object(
        ocr.firestore_service, "save_transcription",
        new_callable=AsyncMock, return_value="external-task"
    ) as save_transcription, patch.object(
        ocr.gcs_service, "download_bytes",
        new_callable=AsyncMock, return_value=b"external-pdf"
    ), patch.object(
        ocr.gcs_service, "delete_file",
        new_callable=AsyncMock
    ), patch.object(
        ocr.gemini_service, "identify_company",
        new_callable=AsyncMock,
        return_value={
            "document_type": "external_document",
            "company_name": "株式会社テスト商会",
        }
    ), patch.object(
        ocr, "match_external_company",
        return_value={"status": "matched", "company": company}
    ), patch.object(
        ocr.gemini_service, "transcribe_external_pdf",
        new_callable=AsyncMock,
        return_value={
            "raw_text": "外部帳票",
            "extracted_data": {},
        }
    ) as transcribe_external_pdf, patch.object(
        ocr.gemini_service, "transcribe_pdf",
        new_callable=AsyncMock
    ) as transcribe_pdf:

        result = await ocr.process_ocr_task(
            payload, task_claims={}, retry_count=0
        )

    assert result["status"] == "success"
    transcribe_external_pdf.assert_awaited_once_with(
        b"external-pdf", company
    )
    transcribe_pdf.assert_not_awaited()

    metadata = save_transcription.await_args.kwargs["metadata"]
    assert metadata == {
        "document_type": "external_document",
        "detected_company_name": "株式会社テスト商会",
        "classification_status": "matched",
        "matched_company_id": "vendor_001",
        "matched_company_name": "株式会社テスト商会",
    }


@pytest.mark.asyncio
async def test_unregistered_external_company_goes_to_needs_review():
    payload = ocr.TaskPayload(
        gcs_uri="gs://test-bucket/unknown-vendor.pdf",
        filename="unknown-vendor.pdf",
        task_id="unknown-vendor-task",
    )

    with patch.object(
        ocr.firestore_service, "get_task_document",
        new_callable=AsyncMock, return_value=None
    ), patch.object(
        ocr.firestore_service, "update_upload_status",
        new_callable=AsyncMock
    ), patch.object(
        ocr.firestore_service, "save_needs_review",
        new_callable=AsyncMock
    ) as save_needs_review, patch.object(
        ocr.gcs_service, "download_bytes",
        new_callable=AsyncMock, return_value=b"unknown-pdf"
    ), patch.object(
        ocr.gcs_service, "delete_file",
        new_callable=AsyncMock
    ) as delete_file, patch.object(
        ocr.gemini_service, "identify_company",
        new_callable=AsyncMock,
        return_value={
            "document_type": "external_document",
            "company_name": "未登録会社",
        }
    ), patch.object(
        ocr, "match_external_company",
        return_value={"status": "not_found", "company": None}
    ), patch.object(
        ocr.gemini_service, "transcribe_external_pdf",
        new_callable=AsyncMock
    ) as transcribe_external_pdf:

        result = await ocr.process_ocr_task(
            payload, task_claims={}, retry_count=0
        )

    assert result["status"] == "needs_review"
    save_needs_review.assert_awaited_once_with(
        task_id="unknown-vendor-task",
        filename="unknown-vendor.pdf",
        document_type="external_document",
        detected_company_name="未登録会社",
        classification_status="not_found",
    )
    transcribe_external_pdf.assert_not_awaited()
    delete_file.assert_awaited_once_with(payload.gcs_uri)


@pytest.mark.asyncio
async def test_unknown_document_type_goes_to_needs_review():
    payload = ocr.TaskPayload(
        gcs_uri="gs://test-bucket/unknown-document.pdf",
        filename="unknown-document.pdf",
        task_id="unknown-document-task",
    )

    with patch.object(
        ocr.firestore_service, "get_task_document",
        new_callable=AsyncMock, return_value=None
    ), patch.object(
        ocr.firestore_service, "update_upload_status",
        new_callable=AsyncMock
    ), patch.object(
        ocr.firestore_service, "save_needs_review",
        new_callable=AsyncMock
    ) as save_needs_review, patch.object(
        ocr.gcs_service, "download_bytes",
        new_callable=AsyncMock, return_value=b"unknown-pdf"
    ), patch.object(
        ocr.gcs_service, "delete_file",
        new_callable=AsyncMock
    ) as delete_file, patch.object(
        ocr.gemini_service, "identify_company",
        new_callable=AsyncMock,
        return_value={
            "document_type": "unknown",
            "company_name": None,
        }
    ), patch.object(
        ocr.gemini_service, "transcribe_pdf",
        new_callable=AsyncMock
    ) as transcribe_pdf, patch.object(
        ocr.gemini_service, "transcribe_external_pdf",
        new_callable=AsyncMock
    ) as transcribe_external_pdf:

        result = await ocr.process_ocr_task(
            payload, task_claims={}, retry_count=0
        )

    assert result["status"] == "needs_review"
    save_needs_review.assert_awaited_once_with(
        task_id="unknown-document-task",
        filename="unknown-document.pdf",
        document_type="unknown",
        detected_company_name=None,
        classification_status="unreadable",
    )
    transcribe_pdf.assert_not_awaited()
    transcribe_external_pdf.assert_not_awaited()
    delete_file.assert_awaited_once_with(payload.gcs_uri)


@pytest.mark.parametrize("match_status", ["ambiguous", "unreadable"])
@pytest.mark.asyncio
async def test_external_company_without_unique_match_goes_to_needs_review(
    match_status,
):
    payload = ocr.TaskPayload(
        gcs_uri="gs://test-bucket/review-company.pdf",
        filename="review-company.pdf",
        task_id=f"review-{match_status}-task",
    )

    with patch.object(
        ocr.firestore_service, "get_task_document",
        new_callable=AsyncMock, return_value=None
    ), patch.object(
        ocr.firestore_service, "update_upload_status",
        new_callable=AsyncMock
    ), patch.object(
        ocr.firestore_service, "save_needs_review",
        new_callable=AsyncMock
    ) as save_needs_review, patch.object(
        ocr.gcs_service, "download_bytes",
        new_callable=AsyncMock, return_value=b"company-pdf"
    ), patch.object(
        ocr.gcs_service, "delete_file",
        new_callable=AsyncMock
    ), patch.object(
        ocr.gemini_service, "identify_company",
        new_callable=AsyncMock,
        return_value={
            "document_type": "external_document",
            "company_name": "判定困難な会社",
        }
    ), patch.object(
        ocr, "match_external_company",
        return_value={"status": match_status, "company": None}
    ), patch.object(
        ocr.gemini_service, "transcribe_external_pdf",
        new_callable=AsyncMock
    ) as transcribe_external_pdf:

        result = await ocr.process_ocr_task(
            payload, task_claims={}, retry_count=0
        )

    assert result["status"] == "needs_review"
    save_needs_review.assert_awaited_once_with(
        task_id=f"review-{match_status}-task",
        filename="review-company.pdf",
        document_type="external_document",
        detected_company_name="判定困難な会社",
        classification_status=match_status,
    )
    transcribe_external_pdf.assert_not_awaited()


@pytest.mark.asyncio
async def test_needs_review_task_is_not_processed_again():
    payload = ocr.TaskPayload(
        gcs_uri="gs://test-bucket/already-reviewed.pdf",
        filename="already-reviewed.pdf",
        task_id="already-reviewed-task",
    )

    with patch.object(
        ocr.firestore_service, "get_task_document",
        new_callable=AsyncMock,
        return_value={"status": "needs_review"},
    ), patch.object(
        ocr.gcs_service, "delete_file",
        new_callable=AsyncMock,
    ) as delete_file, patch.object(
        ocr.gemini_service, "identify_company",
        new_callable=AsyncMock,
    ) as identify_company, patch.object(
        ocr.gemini_service, "transcribe_pdf",
        new_callable=AsyncMock,
    ) as transcribe_pdf, patch.object(
        ocr.gemini_service, "transcribe_external_pdf",
        new_callable=AsyncMock,
    ) as transcribe_external_pdf:

        result = await ocr.process_ocr_task(
            payload, task_claims={}, retry_count=0
        )

    assert result["status"] == "needs_review"
    identify_company.assert_not_awaited()
    transcribe_pdf.assert_not_awaited()
    transcribe_external_pdf.assert_not_awaited()
    delete_file.assert_awaited_once_with(payload.gcs_uri)
