from fastapi import APIRouter, UploadFile, File, HTTPException, Query, status, Depends, Header, Response
from app.services.master_data import (
    get_staff_names,
    get_external_companies,
    match_external_company,
)
from app.task_auth import verify_cloud_task
from app.services.gemini_service import gemini_service
from app.services.firestore_service import firestore_service
from app.services.gcs_service import gcs_service
from app.services.tasks_service import tasks_service
from app.services.document_page_selector import select_ocr_pages
from app.services.pdf_page_selector import extract_pdf_pages
from app.exceptions import PermanentError, TransientError  # ← 追加
from app.firebase_auth import require_totp_user
from typing import Optional, Dict, Any, Annotated, Literal
from pydantic import BaseModel
from datetime import datetime
import uuid
import logging

router = APIRouter()

# 更新リクエスト用データ構造
class UpdateDocumentRequest(BaseModel):
    extracted_data: Optional[Dict[str, Any]] = None
    filename: Optional[str] = None

# Cloud Tasks ペイロード用データ構造
class TaskPayload(BaseModel):
    gcs_uri: str
    filename: str
    task_id: str


# 手動再OCR受付用データ構造
class ManualRetryRequest(BaseModel):
    selected_type: Literal["internal", "external"]
    company_id: Optional[str] = None

async def save_final_failure(payload: TaskPayload, error: str):
    """最終失敗をFirestoreに記録し、一時ファイルを削除する。"""

    try:
        await firestore_service.save_failed_task(
            task_id=payload.task_id,
            filename=payload.filename,
            error=error,
            gcs_uri=payload.gcs_uri,
        )
    except Exception:
        logging.exception("Failed to save final failure record")
        raise HTTPException(
            status_code=500,
            detail="最終失敗の記録に失敗しました"
        )

    try:
        await gcs_service.delete_file(payload.gcs_uri)
    except Exception:
        logging.exception("GCS cleanup failed after final failure")

    return {
        "status": "failed",
        "filename": payload.filename,
        "detail": error
    }

# --- 1. 非同期受付エンドポイント（フロントエンドから呼び出し） ---
@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_pdf(
    file: UploadFile = File(...),
    current_user: dict = Depends(require_totp_user),
):
    """
    PDFをGCSに一時保存し、Cloud Tasksにタスクを投入して即座に完了レスポンスを返す
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="PDFファイルを選択してください。")

    task_id = None
    gcs_uri = None
    history_created = False

    try:
        task_id = str(uuid.uuid4())
        blob_name = f"temp/{task_id}_{file.filename}"

        pdf_bytes = await file.read()
        gcs_uri = await gcs_service.upload_bytes(pdf_bytes, blob_name)

        user_name = (
            current_user.get("name")
            or current_user.get("email")
            or "不明"
        )

        await firestore_service.create_upload_history(
            task_id=task_id,
            filename=file.filename,
            user_name=user_name,
        )

        history_created = True

        await tasks_service.create_ocr_task(
            gcs_uri=gcs_uri,
            filename=file.filename,
            task_id=task_id,
        )

        return {
            "status": "accepted",
            "message": "PDFのアップロードが完了しました。バックグラウンドで解析処理中です。",
            "task_id": task_id,
            "filename": file.filename
        }
    except Exception as e:
        logging.exception("Upload failed")

        if history_created and task_id:
            try:
                await firestore_service.update_upload_status(
                    task_id,
                    status="failed",
                    error=str(e),
                )
            except Exception:
                logging.exception("Failed to update upload history")

        if gcs_uri:
            try:
                await gcs_service.delete_file(gcs_uri)
            except Exception:
                logging.exception("Failed to clean up uploaded PDF")

        raise HTTPException(
            status_code=500,
            detail="ファイル受領処理に失敗しました。",
        )

def prepare_manual_retry(existing: dict) -> dict:
    """Firestoreの手動再OCR指定を検証し、OCR用の設定を組み立てる。"""
    selected_type = existing.get("retry_selected_type")

    if selected_type not in ("internal", "external"):
        raise PermanentError("手動再OCRの種別が不正です")

    original_field = (
        "internal_page_numbers"
        if selected_type == "internal"
        else "external_page_numbers"
    )
    original_pages = existing.get(original_field)
    retry_pages = existing.get("retry_page_numbers")

    def valid_pages(pages):
        return (
            isinstance(pages, list)
            and bool(pages)
            and all(
                isinstance(number, int)
                and not isinstance(number, bool)
                and number >= 1
                for number in pages
            )
            and len(set(pages)) == len(pages)
        )

    if not valid_pages(original_pages) or not valid_pages(retry_pages):
        raise PermanentError("手動再OCRのページ指定が不正です")

    if not set(retry_pages).issubset(set(original_pages)):
        raise PermanentError("元の分類対象に含まれないページが指定されています")

    excluded_pages = existing.get("excluded_page_numbers") or []
    if not isinstance(excluded_pages, list):
        raise PermanentError("除外ページの指定が不正です")

    if set(retry_pages).intersection(excluded_pages):
        raise PermanentError("OCR対象から除外されたページが指定されています")

    if selected_type == "internal":
        return {
            "document_type": "internal_report",
            "internal_page_numbers": retry_pages,
            "external_page_numbers": [],
            "excluded_page_numbers": existing.get("excluded_page_numbers") or [],
            "page_numbers": retry_pages,
            "company": None,
            "metadata": {
                "document_type": "internal_report",
                "selected_page_numbers": retry_pages,
                "internal_page_numbers": retry_pages,
                "external_page_numbers": [],
                "classification_status": "manual_selection",
                "detected_company_name": None,
                "matched_company_id": None,
                "matched_company_name": None,
            },
        }

    company_id = existing.get("retry_company_id")
    company = next(
        (
            item for item in get_external_companies()
            if item["id"] == company_id
        ),
        None,
    )

    if not company:
        raise PermanentError("指定された外注先がマスターに存在しません")

    return {
        "document_type": "external_report",
        "internal_page_numbers": [],
        "external_page_numbers": retry_pages,
        "excluded_page_numbers": existing.get("excluded_page_numbers") or [],
        "page_numbers": retry_pages,
        "company": company,
        "metadata": {
            "document_type": "external_document",
            "selected_page_numbers": retry_pages,
            "internal_page_numbers": [],
            "external_page_numbers": retry_pages,
            "classification_status": "manual_selection",
            "detected_company_name": company["name"],
            "matched_company_id": company["id"],
            "matched_company_name": company["name"],
        },
    }


# --- 2. バックグラウンドワーカーエンドポイント（Cloud Tasks から呼び出し） ---

@router.post("/process-task")
async def process_ocr_task(
    payload: TaskPayload,
    task_claims: dict = Depends(verify_cloud_task),
    retry_count: int = Header(default=0, alias="X-CloudTasks-TaskRetryCount"),
):
    """
    Cloud Tasksから実行されるバックグラウンドOCR処理。
    同じtask_idの再実行による重複保存を防止する。
    """
    manual_retry = False
    manual_retry_request_id = None

    try:
        # 1. 完了済みなら再処理しない
        existing = await firestore_service.get_task_document(payload.task_id)
        if existing and existing.get("status") in ("completed", "needs_review"):
            logging.info(f"[IDEMPOTENT] Task already completed: {payload.task_id}")
            if existing.get("status") == "completed":
                try:
                    await gcs_service.delete_file(payload.gcs_uri)
                except Exception:
                    logging.exception("GCS cleanup failed for completed task")
            return {
                "status": existing.get("status"),
                "doc_id": payload.task_id,
                "filename": payload.filename
            }

        # 手動再OCRかどうかを確認し、受付IDを保持する
        manual_retry = bool(existing and existing.get("manual_retry") is True)
        if manual_retry:
            manual_retry_request_id = existing.get("retry_request_id")

        # 2. PDFダウンロード・OCR解析
        await firestore_service.update_upload_status(
            payload.task_id,
            status="processing",
            retry_count=retry_count,
        )
        pdf_bytes = await gcs_service.download_bytes(payload.gcs_uri)

        if manual_retry:
            # 手動再OCRでは分類をやり直さず、ユーザーの選択を使う
            selection = prepare_manual_retry(existing)
            document_type = selection["document_type"]
            internal_page_numbers = selection["internal_page_numbers"]
            external_page_numbers = selection["external_page_numbers"]
            page_numbers = selection["page_numbers"]
            metadata = dict(selection["metadata"])
            company = selection["company"]
            company_name = company["name"] if company else None
        else:
            # 通常OCRは従来どおりページ単位で分類する
            classification = await gemini_service.classify_pages(pdf_bytes)
            selection = select_ocr_pages(classification)

            document_type = selection["document_type"]
            internal_page_numbers = selection["internal_page_numbers"]
            external_page_numbers = selection["external_page_numbers"]
            page_numbers = selection["page_numbers"]

            stored_document_type = {
                "internal_report": "internal_report",
                "external_report": "external_document",
                "mixed": "mixed",
            }.get(document_type, "unknown")

            metadata = {
                "document_type": stored_document_type,
                "selected_page_numbers": page_numbers,
            }

            if document_type == "mixed":
                metadata.update({
                    "internal_page_numbers": internal_page_numbers,
                    "external_page_numbers": external_page_numbers,
                    "excluded_page_numbers": selection["excluded_page_numbers"],
                })
            company = None
            company_name = None

        # 社内・外部の報告書が混在している場合はOCRせず確認待ちにする
        if document_type == "mixed":
            await firestore_service.save_needs_review(
                task_id=payload.task_id,
                filename=payload.filename,
                document_type="mixed",
                detected_company_name=None,
                classification_status="mixed",
                gcs_uri=payload.gcs_uri,
                internal_page_numbers=internal_page_numbers,
                external_page_numbers=external_page_numbers,
                excluded_page_numbers=selection["excluded_page_numbers"],
            )
            return {
                "status": "needs_review",
                "doc_id": payload.task_id,
                "filename": payload.filename,
            }

        if document_type == "unknown" or not page_numbers:
            await firestore_service.save_needs_review(
                task_id=payload.task_id,
                filename=payload.filename,
                document_type="unknown",
                detected_company_name=None,
                classification_status="unreadable",
                gcs_uri=payload.gcs_uri,
                internal_page_numbers=internal_page_numbers,
                external_page_numbers=external_page_numbers,
                excluded_page_numbers=selection["excluded_page_numbers"],
            )
            return {
                "status": "needs_review",
                "doc_id": payload.task_id,
                "filename": payload.filename,
            }

        # 通常OCRでは外部ページの発行会社を照合する。
        # 手動再OCRではprepare_manual_retry()で取得済みの会社情報を使う。
        if not manual_retry and external_page_numbers:
            company_names = sorted({
                name.strip()
                for name in selection["external_company_names"]
                if isinstance(name, str) and name.strip()
            })

            if len(company_names) != 1:
                classification_status = (
                    "ambiguous" if len(company_names) > 1 else "unreadable"
                )
                detected_company_name = (
                    "、".join(company_names) if company_names else None
                )
                await firestore_service.save_needs_review(
                    task_id=payload.task_id,
                    filename=payload.filename,
                    document_type="external_document",
                    detected_company_name=detected_company_name,
                    classification_status=classification_status,
                    gcs_uri=payload.gcs_uri,
                    internal_page_numbers=internal_page_numbers,
                    external_page_numbers=external_page_numbers,
                    excluded_page_numbers=selection["excluded_page_numbers"],
                )
                return {
                    "status": "needs_review",
                    "doc_id": payload.task_id,
                    "filename": payload.filename,
                }

            company_name = company_names[0]
            match = match_external_company(company_name)

            if match["status"] != "matched":
                await firestore_service.save_needs_review(
                    task_id=payload.task_id,
                    filename=payload.filename,
                    document_type="external_document",
                    detected_company_name=company_name,
                    classification_status=match["status"],
                    gcs_uri=payload.gcs_uri,
                    internal_page_numbers=internal_page_numbers,
                    external_page_numbers=external_page_numbers,
                    excluded_page_numbers=selection["excluded_page_numbers"],
                )
                return {
                    "status": "needs_review",
                    "doc_id": payload.task_id,
                    "filename": payload.filename,
                }

            company = match["company"]

            metadata.update({
                "detected_company_name": company_name,
                "classification_status": "matched",
                "matched_company_id": company["id"],
                "matched_company_name": company["name"],
            })

        # 社内ページと外部ページを独立したPDFに分けてOCRする
        if internal_page_numbers:
            internal_pdf = extract_pdf_pages(
                pdf_bytes, internal_page_numbers
            )
            internal_result = await gemini_service.transcribe_pdf(
                internal_pdf
            )
        else:
            internal_result = None

        if external_page_numbers:
            external_pdf = extract_pdf_pages(
                pdf_bytes, external_page_numbers
            )
            external_result = await gemini_service.transcribe_external_pdf(
                external_pdf, company
            )
        else:
            external_result = None

        # 保存用の基本データを決定する
        if document_type == "external_report":
            result_json = external_result
        else:
            result_json = internal_result

        # OCR結果の日付をISO形式に整える
        def normalize_date(result):
            if not result:
                return

            extracted_data = result.get("extracted_data", {})
            if extracted_data and extracted_data.get("date"):
                try:
                    extracted_data["date"] = datetime.strptime(
                        str(extracted_data["date"]), "%Y-%m-%d"
                    ).date().isoformat()
                except (ValueError, TypeError):
                    pass

        normalize_date(internal_result)
        normalize_date(external_result)

        # 外部OCR結果は専用フィールドにも保存する
        if external_result:
            metadata.update({
                "external_raw_text": external_result.get("raw_text", ""),
                "external_extracted_data": external_result.get(
                    "extracted_data", {}
                ),
            })

        # 手動再OCR成功時は、古い確認待ち・再試行情報をクリアする
        if manual_retry:
            metadata.update({
                "manual_retry": False,
                "retry_selected_type": None,
                "retry_company_id": None,
                "retry_company_name": None,
                "retry_page_numbers": [],
                "retry_request_id": None,
                "error": None,
            })
            if document_type == "internal_report":
                metadata.update({
                    "external_raw_text": "",
                    "external_extracted_data": {},
                })

        # 4. Firestore保存
        doc_id = await firestore_service.save_transcription(
            task_id=payload.task_id,
            filename=payload.filename,
            result_json=result_json,
            metadata=metadata,
        )

        # 5. GCS一時ファイル削除
        try:
            await gcs_service.delete_file(payload.gcs_uri)
        except Exception:
            logging.exception("GCS cleanup failed after successful OCR")

        return {
            "status": "success",
            "doc_id": doc_id,
            "filename": payload.filename
        }

    except PermanentError as e:
        logging.error(f"[PERMANENT] {payload.filename}: {e}")

        if manual_retry:
            await firestore_service.restore_manual_retry_to_review(
                payload.task_id,
                manual_retry_request_id,
                str(e),
            )
            return {
                "status": "needs_review",
                "doc_id": payload.task_id,
                "filename": payload.filename,
                "detail": str(e),
            }

        try:
            await firestore_service.save_failed_task(
                task_id=payload.task_id,
                filename=payload.filename,
                error=str(e),
                gcs_uri=payload.gcs_uri,
            )
        except Exception:
            logging.exception("Failed to save permanent failure record")
            raise HTTPException(status_code=500, detail="失敗記録の保存に失敗しました")

        try:
            await gcs_service.delete_file(payload.gcs_uri)
        except Exception:
            logging.exception("GCS cleanup failed after permanent failure")

        return {
            "status": "permanent_failure",
            "filename": payload.filename,
            "detail": str(e)
        }

    except TransientError as e:
        logging.warning(
            f"[TRANSIENT] {payload.filename}: {e} (retry_count={retry_count})"
        )

        if retry_count >= 99:
            message = f"再試行上限に到達しました: {e}"
            if manual_retry:
                await firestore_service.restore_manual_retry_to_review(
                    payload.task_id, manual_retry_request_id, message
                )
                return {
                    "status": "needs_review",
                    "doc_id": payload.task_id,
                    "filename": payload.filename,
                    "detail": message,
                }
            return await save_final_failure(payload, message)

        await firestore_service.update_upload_status(
            payload.task_id,
            status="retrying",
            retry_count=retry_count,
            error=str(e),
        )

        raise HTTPException(
            status_code=500,
            detail=f"一時的な処理エラー: {type(e).__name__}"
        )

    except Exception as e:
        logging.exception(f"[UNKNOWN] Task processing failed: {payload.filename}")

        if retry_count >= 99:
            message = (
                "予期しないエラーで再試行上限に到達しました: "
                f"{type(e).__name__}"
            )
            if manual_retry:
                await firestore_service.restore_manual_retry_to_review(
                    payload.task_id, manual_retry_request_id, message
                )
                return {
                    "status": "needs_review",
                    "doc_id": payload.task_id,
                    "filename": payload.filename,
                    "detail": message,
                }
            return await save_final_failure(payload, message)

        await firestore_service.update_upload_status(
            payload.task_id,
            status="retrying",
            retry_count=retry_count,
            error=str(e),
        )

        raise HTTPException(
            status_code=500,
            detail=f"OCR解析・保存処理に失敗しました: {type(e).__name__}"
        )

# --- 既存のエンドポイント（変更なし） ---
# --- アップロード履歴取得API ---
@router.get("/upload-history")
async def get_upload_history(
    limit: int = Query(10, ge=1, le=50),
    cursor: Optional[str] = Query(None),
    current_user: dict = Depends(require_totp_user),
):
    try:
        history = await firestore_service.get_upload_history(
            limit=limit,
            start_after=cursor,
        )
        return history
    except Exception:
        logging.exception("Failed to retrieve upload history")
        raise HTTPException(
            status_code=500,
            detail="アップロード履歴の取得に失敗しました",
        )

@router.get("/documents/{task_id}/preview")
async def preview_document(
    task_id: str,
    current_user: dict = Depends(require_totp_user),
):
    """確認待ちPDFを認証済みユーザーにプレビュー表示する"""
    try:
        document = await firestore_service.get_task_document(task_id)

        if not document:
            raise HTTPException(status_code=404, detail="対象の書類が見つかりません")

        if document.get("status") != "needs_review":
            raise HTTPException(status_code=403, detail="確認待ちの書類ではありません")

        gcs_uri = document.get("gcs_uri")
        expected_prefix = f"gs://{gcs_service.bucket_name}/"

        if not isinstance(gcs_uri, str) or not gcs_uri.startswith(expected_prefix):
            raise HTTPException(status_code=404, detail="PDFファイルが見つかりません")

        if not gcs_uri[len(expected_prefix):]:
            raise HTTPException(status_code=404, detail="PDFファイルが見つかりません")

        pdf_bytes = await gcs_service.download_bytes(gcs_uri)

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'inline; filename="preview.pdf"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    except HTTPException:
        raise
    except Exception:
        logging.exception("Failed to preview document: %s", task_id)
        raise HTTPException(
            status_code=500,
            detail="PDFプレビューの取得に失敗しました",
        )


@router.get("/documents")
async def get_documents(
    limit: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(require_totp_user),
):
    try:
        docs = await firestore_service.get_documents(limit=limit)
        return {"documents": docs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search")
async def search_documents(
    date: Optional[str] = Query(None, description="日付ピンポイント (YYYY-MM-DD)"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    customer: Optional[str] = Query(None, description="顧客名/納入先"),
    customer_type: Optional[str] = Query(None, description="得意先区分 (own_lease / client)"),  # ← 追加
    machine_name: Optional[str] = Query(None, description="機種/型式"),
    machine_category: Optional[str] = Query(None, description="機械分類 (重機 / 小物 / 車両)"),
    management_no: Optional[str] = Query(None, description="管理番号/機番"),
    repair_staff: Optional[str] = Query(None, description="修理担当者"),
    repair_summary: Optional[str] = Query(None, description="修理概要/症状"),
    part_name: Optional[str] = Query(None, description="使用部品名"),
    part_no: Optional[str] = Query(None, description="部品番号"),      # ← 追加
    supplier: Optional[str] = Query(None, description="部品提供先"),   # ← 追加
    status: Optional[str] = Query(None, description="処理ステータス (completed / failed)"),
    repair_location_type: Optional[str] = Query(None, description="作業場所区分 (on_site / dispatch)"),
        has_tokujiken: Optional[bool] = Query(None, description="特自検の有無"),
    current_user: dict = Depends(require_totp_user),
):
    try:
        search_params = {
            "date": date,
            "start_date": start_date,
            "end_date": end_date,
            "customer": customer,
            "customer_type": customer_type,
            "machine_name": machine_name,
            "machine_category": machine_category,
            "management_no": management_no,
            "repair_staff": repair_staff,
            "repair_summary": repair_summary,
            "part_name": part_name,
            "part_no": part_no,      # ← 追加
            "supplier": supplier,    # ← 追加
            "status": status,  # ← 追加
            "repair_location_type": repair_location_type,  # ← 追加
            "has_tokujiken": has_tokujiken,  # ← 追加
        }

        active_params = {
            k: str(v).strip()
            for k, v in search_params.items()
            if v is not None and str(v).strip() != ""
        }

        results = await firestore_service.search_documents(search_params=active_params)
        return {"results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/staff")
async def get_staff_list(
    current_user: dict = Depends(require_totp_user),
):
    """担当者マスターから担当者一覧を取得する。"""
    try:
        staff_names = sorted(get_staff_names())
        return {"staff": staff_names}
    except Exception:
        logging.exception("担当者一覧の取得に失敗しました")
        raise HTTPException(
            status_code=500,
            detail="担当者一覧の取得に失敗しました",
        )


@router.get("/external-companies")
async def get_external_company_list(
    current_user: dict = Depends(require_totp_user),
):
    """外注先マスターから外注先一覧を取得する。"""
    try:
        companies = [
            {
                "id": company["id"],
                "name": company["name"],
            }
            for company in get_external_companies()
        ]
        companies.sort(key=lambda company: company["name"])
        return {"companies": companies}
    except Exception:
        logging.exception("外注先一覧の取得に失敗しました")
        raise HTTPException(
            status_code=500,
            detail="外注先一覧の取得に失敗しました",
        )


@router.post("/documents/{task_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_document_ocr(
    task_id: str,
    request: ManualRetryRequest,
    current_user: dict = Depends(require_totp_user),
):
    """確認待ち書類の指定ページを手動で再OCRする。"""
    try:
        document = await firestore_service.get_task_document(task_id)

        if not document:
            raise HTTPException(status_code=404, detail="対象の書類が見つかりません")

        if document.get("status") != "needs_review":
            raise HTTPException(status_code=409, detail="確認待ちの書類ではありません")

        gcs_uri = document.get("gcs_uri")
        expected_prefix = f"gs://{gcs_service.bucket_name}/"

        if (
            not isinstance(gcs_uri, str)
            or not gcs_uri.startswith(expected_prefix)
            or not gcs_uri[len(expected_prefix):]
        ):
            raise HTTPException(status_code=404, detail="PDFファイルが見つかりません")

        page_field = (
            "internal_page_numbers"
            if request.selected_type == "internal"
            else "external_page_numbers"
        )
        page_numbers = document.get(page_field)

        if (
            not isinstance(page_numbers, list)
            or not page_numbers
            or any(
                not isinstance(number, int)
                or isinstance(number, bool)
                or number < 1
                for number in page_numbers
            )
            or len(set(page_numbers)) != len(page_numbers)
        ):
            raise HTTPException(status_code=400, detail="再OCR対象ページが不正です")

        company_id = None
        company_name = None

        if request.selected_type == "external":
            if not request.company_id:
                raise HTTPException(status_code=400, detail="外注先を選択してください")

            company = next(
                (
                    item for item in get_external_companies()
                    if item["id"] == request.company_id
                ),
                None,
            )
            if not company:
                raise HTTPException(status_code=400, detail="指定された外注先が見つかりません")

            company_id = company["id"]
            company_name = company["name"]

        queued = await firestore_service.queue_manual_ocr_retry(
            task_id=task_id,
            selected_type=request.selected_type,
            company_id=company_id,
            company_name=company_name,
        )

        if not queued.get("accepted"):
            reason = queued.get("reason")
            if reason == "not_found":
                raise HTTPException(status_code=404, detail="対象の書類が見つかりません")
            if reason == "invalid_status":
                raise HTTPException(status_code=409, detail="確認待ちの書類ではありません")
            if reason == "missing_gcs_uri":
                raise HTTPException(status_code=404, detail="PDFファイルが見つかりません")
            if reason == "no_pages":
                raise HTTPException(status_code=400, detail="再OCR対象ページがありません")
            if reason == "missing_company":
                raise HTTPException(status_code=400, detail="外注先を選択してください")
            raise HTTPException(status_code=400, detail="再OCRを受け付けできません")

        try:
            await tasks_service.create_ocr_task(
                gcs_uri=queued["gcs_uri"],
                filename=queued["filename"] or document.get("filename") or "document.pdf",
                task_id=task_id,
            )
        except Exception:
            logging.exception("Cloud Tasksへの手動再OCR登録に失敗しました: %s", task_id)
            await firestore_service.rollback_manual_ocr_retry(
                task_id=task_id,
                request_id=queued["request_id"],
            )
            raise HTTPException(
                status_code=503,
                detail="再OCRタスクの登録に失敗しました。もう一度お試しください。",
            )

        return {
            "status": "queued",
            "task_id": task_id,
            "selected_type": request.selected_type,
            "page_numbers": queued["page_numbers"],
        }

    except HTTPException:
        raise
    except Exception:
        logging.exception("手動再OCRの受付に失敗しました: %s", task_id)
        raise HTTPException(
            status_code=500,
            detail="再OCRの受付に失敗しました",
        )


@router.get("/analytics")
async def get_analytics(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    machine_category: Optional[str] = Query(None, description="機械分類"),
    machine_name: Optional[str] = None,
    repair_staff: Optional[str] = Query(None, description="担当者"),
    customer_type: Optional[str] = Query(None, description="顧客区分"),
    repair_location_type: Optional[str] = Query(None, description="修理場所"),
    has_tokujiken: Optional[bool] = Query(None, description="特自検の有無"),
    current_user: dict = Depends(require_totp_user),
):
    """条件を指定して機械分類ごとの作業者別集計を取得する。"""
    try:
        for label, value in [("開始日", start_date), ("終了日", end_date)]:
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    raise HTTPException(
                        status_code=400,
                        detail=f"{label}はYYYY-MM-DD形式で指定してください",
                    )

        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=400,
                detail="開始日は終了日以前の日付を指定してください",
            )

        if machine_category and machine_category not in ["重機", "小物", "車両"]:
            raise HTTPException(status_code=400, detail="機械分類の指定が正しくありません")

        if customer_type and customer_type not in ["own_lease", "client"]:
            raise HTTPException(status_code=400, detail="顧客区分の指定が正しくありません")

        if repair_location_type and repair_location_type not in ["on_site", "dispatch"]:
            raise HTTPException(status_code=400, detail="修理場所の指定が正しくありません")

        if machine_name is not None:
            machine_name = machine_name.strip() or None

        if repair_staff is not None:
            repair_staff = repair_staff.strip() or None

        results = await firestore_service.get_machine_category_staff_analytics(
            start_date=start_date,
            end_date=end_date,
            machine_category=machine_category,
            machine_name=machine_name,
            repair_staff=repair_staff,
            customer_type=customer_type,
            repair_location_type=repair_location_type,
            has_tokujiken=has_tokujiken,
        )
        return {"results": results}

    except HTTPException:
        raise
    except Exception:
        logging.exception("分析データの取得に失敗しました")
        raise HTTPException(status_code=500, detail="分析データの取得に失敗しました")


@router.get("/detailed-analytics")
async def get_detailed_analytics(
    aggregation_type: str = Query(..., description="集計種別: staff / supplier"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    customer: Optional[str] = None,
    machine_name: Optional[str] = None,
    management_no: Optional[str] = None,
    site_filter: Optional[str] = None,
    repair_staff: Optional[str] = None,
    supplier: Optional[str] = None,
    parts_offset: Annotated[int, Query(ge=0)] = 0,
    current_user: dict = Depends(require_totp_user),
):
    """作業者別または仕入先別の詳細集計を取得する。"""
    try:
        if aggregation_type not in ["staff", "supplier"]:
            raise HTTPException(
                status_code=400,
                detail="集計種別は staff または supplier を指定してください",
            )

        for label, value in [("開始日", start_date), ("終了日", end_date)]:
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    raise HTTPException(
                        status_code=400,
                        detail=f"{label}はYYYY-MM-DD形式で指定してください",
                    )

        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=400,
                detail="開始日は終了日以前の日付を指定してください",
            )

        allowed_customers = [
            "厚木リース機",
            "相模原リース機",
            "大和リース機",
            "町田リース機",
            "双葉リース機",
            "先方機",
        ]
        if customer and customer not in allowed_customers:
            raise HTTPException(status_code=400, detail="得意先の指定が正しくありません")

        allowed_sites = [
            "大和", "町田", "厚木", "相模原", "工場", "第２", "出張修理"
        ]
        if site_filter and site_filter not in allowed_sites:
            raise HTTPException(status_code=400, detail="現場名の指定が正しくありません")

        machine_name = machine_name.strip() if machine_name else None
        management_no = management_no.strip() if management_no else None
        customer = customer.strip() if customer else None
        site_filter = site_filter.strip() if site_filter else None
        repair_staff = repair_staff.strip() if repair_staff else None
        supplier = supplier.strip() if supplier else None

        if aggregation_type == "staff" and not repair_staff:
            raise HTTPException(
                status_code=400,
                detail="作業者名を指定してください",
            )

        if aggregation_type == "supplier" and not supplier:
            raise HTTPException(
                status_code=400,
                detail="仕入先名を指定してください",
            )

        analytics_params = {
            "aggregation_type": aggregation_type,
            "start_date": start_date,
            "end_date": end_date,
            "customer": customer,
            "machine_name": machine_name,
            "management_no": management_no,
            "site_filter": site_filter,
            "repair_staff": repair_staff,
            "supplier": supplier,
        }

        if aggregation_type == "supplier" and parts_offset > 0:
            analytics_params["parts_offset"] = parts_offset

        results = await firestore_service.get_detailed_analytics(
            **analytics_params
        )
        return {"results": results}

    except HTTPException:
        raise
    except Exception:
        logging.exception("詳細集計データの取得に失敗しました")
        raise HTTPException(
            status_code=500,
            detail="詳細集計データの取得に失敗しました",
        )


@router.put("/documents/{doc_id}")
async def update_document(
    doc_id: str,
    payload: UpdateDocumentRequest,
    current_user: dict = Depends(require_totp_user),
):
    try:
        update_data = payload.model_dump(exclude_unset=True)
        if not update_data:
            raise HTTPException(status_code=400, detail="更新対象のデータがありません")

        success = await firestore_service.update_document(doc_id, update_data)
        if not success:
            raise HTTPException(status_code=404, detail="対象のドキュメントが見つかりません")
        return {"message": "更新が完了しました", "id": doc_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    current_user: dict = Depends(require_totp_user),
):
    try:
        success = await firestore_service.delete_document(doc_id)
        if not success:
            raise HTTPException(status_code=404, detail="対象のドキュメントが見つかりません")
        return {"message": "削除が完了しました", "id": doc_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
        
