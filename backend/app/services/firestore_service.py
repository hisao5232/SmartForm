from google.cloud import firestore
from datetime import datetime, timezone
import uuid
import re


class FirestoreService:
    def __init__(self):
        self.db = firestore.AsyncClient()

    def _format_doc(self, doc_dict: dict) -> dict:
        """
        datetime オブジェクトを JSON シリアライズ可能な ISO 文字列に変換するヘルパー関数
        """
        if "created_at" in doc_dict and isinstance(doc_dict["created_at"], datetime):
            doc_dict["created_at"] = doc_dict["created_at"].isoformat()
        if "updated_at" in doc_dict and isinstance(doc_dict["updated_at"], datetime):
            doc_dict["updated_at"] = doc_dict["updated_at"].isoformat()
        if "uploaded_at" in doc_dict and isinstance(doc_dict["uploaded_at"], datetime):
            doc_dict["uploaded_at"] = doc_dict["uploaded_at"].isoformat()
        return doc_dict

    async def create_upload_history(
        self,
        task_id: str,
        filename: str,
        user_name: str,
    ) -> str:
        """アップロード受付時の履歴を作成"""
        now = datetime.now(timezone.utc)
        data = {
            "id": task_id,
            "filename": filename,
            "user_name": user_name,
            "status": "queued",
            "retry_count": 0,
            "uploaded_at": now,
            "created_at": now,
            "raw_text": "",
            "extracted_data": {},
        }
        await self.db.collection("transcriptions").document(task_id).set(data)
        return task_id

    async def update_upload_status(
        self,
        task_id: str,
        status: str,
        retry_count: int | None = None,
        error: str | None = None,
    ) -> None:
        """アップロード履歴の状態を更新"""
        update_data = {
            "status": status,
            "updated_at": datetime.now(timezone.utc),
        }
        if retry_count is not None:
            update_data["retry_count"] = retry_count
        if error is not None:
            update_data["error"] = error

        await self.db.collection("transcriptions").document(task_id).update(
            update_data
        )

    async def get_upload_history(
        self,
        limit: int = 10,
        start_after: str | None = None,
    ) -> dict:
        """アップロード履歴をカーソル方式で取得"""
        query = (
            self.db.collection("transcriptions")
            .order_by("uploaded_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )

        if start_after:
            cursor_doc = await self.db.collection("transcriptions").document(
                start_after
            ).get()
            if cursor_doc.exists:
                query = query.start_after(cursor_doc)

        docs = await query.get()
        items = [self._format_doc(doc.to_dict()) for doc in docs]

        # GCS URIは内部情報のため、履歴APIのレスポンスには含めない
        for item in items:
            item.pop("gcs_uri", None)

        return {
            "items": items,
            "next_cursor": docs[-1].id if len(docs) == limit else None,
        }
    async def get_task_document(self, task_id: str) -> dict | None:
        """task_idに対応するFirestoreドキュメントを取得"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        doc = await doc_ref.get()
        if not doc.exists:
            return None
        return self._format_doc(doc.to_dict())

    async def save_transcription(
        self,
        task_id: str,
        filename: str,
        result_json: dict,
        metadata: dict | None = None,
    ) -> str:
        """解析結果をtask_idをドキュメントIDとして保存"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        existing = await doc_ref.get()

        if existing.exists and existing.to_dict().get("status") == "completed":
            return task_id

        data = {
            "id": task_id,
            "filename": filename,
            "status": "completed",
            "raw_text": result_json.get("raw_text", ""),
            "extracted_data": result_json.get("extracted_data", {}),
            "created_at": datetime.now(timezone.utc)
        }
        if metadata:
            data.update(metadata)

        await doc_ref.set(data, merge=True)
        return task_id

    async def save_failed_task(
        self, task_id: str, filename: str, error: str, gcs_uri: str = ""
    ) -> str:
        """恒久的エラーの記録をtask_idをドキュメントIDとして保存"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        existing = await doc_ref.get()

        if existing.exists and existing.to_dict().get("status") == "completed":
            return task_id

        data = {
            "id": task_id,
            "filename": filename,
            "status": "failed",
            "error": error,
            "gcs_uri": gcs_uri,
            "raw_text": "",
            "extracted_data": {},
            "created_at": datetime.now(timezone.utc)
        }
        await doc_ref.set(data, merge=True)
        return task_id

    async def save_needs_review(
        self,
        task_id: str,
        filename: str,
        document_type: str,
        detected_company_name: str | None,
        classification_status: str,
        matched_company: dict | None = None,
        gcs_uri: str | None = None,
        internal_page_numbers: list[int] | None = None,
        external_page_numbers: list[int] | None = None,
        excluded_page_numbers: list[int] | None = None,
    ) -> str:
        """帳票の識別・会社照合ができない場合に確認待ちとして保存"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        existing = await doc_ref.get()

        if existing.exists and existing.to_dict().get("status") in (
            "completed", "needs_review"
        ):
            return task_id

        matched_company = matched_company or {}
        now = datetime.now(timezone.utc)

        data = {
            "id": task_id,
            "filename": filename,
            "status": "needs_review",
            "document_type": document_type,
            "detected_company_name": detected_company_name,
            "classification_status": classification_status,
            "matched_company_id": matched_company.get("id"),
            "matched_company_name": matched_company.get("name"),
            "gcs_uri": gcs_uri,
            "internal_page_numbers": internal_page_numbers or [],
            "external_page_numbers": external_page_numbers or [],
            "excluded_page_numbers": excluded_page_numbers or [],
            "raw_text": "",
            "extracted_data": {},
            "updated_at": now,
        }
        await doc_ref.set(data, merge=True)
        return task_id

    async def queue_manual_ocr_retry(
        self,
        task_id: str,
        selected_type: str,
        company_id: str | None = None,
        company_name: str | None = None,
    ) -> dict:
        """確認待ち書類の手動再OCRをトランザクションで受付する。"""
        if selected_type not in ("internal", "external"):
            return {"accepted": False, "reason": "invalid_type"}

        request_id = str(uuid.uuid4())
        doc_ref = self.db.collection("transcriptions").document(task_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def _queue(transaction):
            snapshot = await doc_ref.get(transaction=transaction)

            if not snapshot.exists:
                return {"accepted": False, "reason": "not_found"}

            data = snapshot.to_dict() or {}

            if data.get("status") != "needs_review":
                return {"accepted": False, "reason": "invalid_status"}

            gcs_uri = data.get("gcs_uri")
            if not isinstance(gcs_uri, str) or not gcs_uri.strip():
                return {"accepted": False, "reason": "missing_gcs_uri"}

            page_field = (
                "internal_page_numbers"
                if selected_type == "internal"
                else "external_page_numbers"
            )
            page_numbers = data.get(page_field) or []

            if not isinstance(page_numbers, list) or not page_numbers:
                return {"accepted": False, "reason": "no_pages"}

            if selected_type == "external" and not company_id:
                return {"accepted": False, "reason": "missing_company"}

            now = datetime.now(timezone.utc)
            transaction.update(
                doc_ref,
                {
                    "status": "queued",
                    "manual_retry": True,
                    "retry_selected_type": selected_type,
                    "retry_company_id": company_id,
                    "retry_company_name": company_name,
                    "retry_page_numbers": page_numbers,
                    "retry_request_id": request_id,
                    "updated_at": now,
                },
            )

            return {
                "accepted": True,
                "gcs_uri": gcs_uri,
                "filename": data.get("filename"),
                "page_numbers": page_numbers,
                "selected_type": selected_type,
                "company_id": company_id,
                "company_name": company_name,
                "request_id": request_id,
            }

        return await _queue(transaction)

    async def rollback_manual_ocr_retry(
        self,
        task_id: str,
        request_id: str,
    ) -> bool:
        """Cloud Tasks登録失敗時、同じ受付リクエストの状態だけを戻す。"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def _rollback(transaction):
            snapshot = await doc_ref.get(transaction=transaction)

            if not snapshot.exists:
                return False

            data = snapshot.to_dict() or {}

            if (
                data.get("status") != "queued"
                or data.get("retry_request_id") != request_id
            ):
                return False

            transaction.update(
                doc_ref,
                {
                    "status": "needs_review",
                    "manual_retry": False,
                    "retry_selected_type": None,
                    "retry_company_id": None,
                    "retry_company_name": None,
                    "retry_page_numbers": [],
                    "retry_request_id": None,
                    "updated_at": datetime.now(timezone.utc),
                },
            )
            return True

        return await _rollback(transaction)

    async def restore_manual_retry_to_review(
        self,
        task_id: str,
        request_id: str,
        error: str,
    ) -> bool:
        """手動再OCRの最終失敗時、元PDFを保持して確認待ちに戻す。"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def _restore(transaction):
            snapshot = await doc_ref.get(transaction=transaction)

            if not snapshot.exists:
                return False

            data = snapshot.to_dict() or {}

            if (
                data.get("status") != "processing"
                or data.get("manual_retry") is not True
                or data.get("retry_request_id") != request_id
            ):
                return False

            transaction.update(
                doc_ref,
                {
                    "status": "needs_review",
                    "manual_retry": False,
                    "retry_selected_type": None,
                    "retry_company_id": None,
                    "retry_company_name": None,
                    "retry_page_numbers": [],
                    "retry_request_id": None,
                    "error": error,
                    "updated_at": datetime.now(timezone.utc),
                },
            )
            return True

        return await _restore(transaction)

    async def get_documents(self, limit: int = 20) -> list:
        """
        OCR完了・失敗したドキュメントだけを最新順で取得
        """
        query = (
            self.db.collection("transcriptions")
            .where(
                filter=firestore.FieldFilter(
                    "status", "in", ["completed", "failed"]
                )
            )
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        docs = await query.get()

        results = []
        for doc in docs:
            data = self._format_doc(doc.to_dict())

            if data.get("status") not in ("completed", "failed"):
                continue

            results.append(data)

            if len(results) >= limit:
                break

        return results

    async def search_documents(self, search_params: dict) -> list:
        """
        指定された複数のパラメータで AND 判定（検索項目間）、部分一致検索、日付範囲指定を実施。
        テキスト項目（機械名、部品名等）の内部は全角・半角スペース区切りで OR（いずれかに一致）判定。
        status を指定した場合、完全一致でそのステータス（completed / failed）のみに絞り込む。
        """
        query = (
            self.db.collection("transcriptions")
            .where(
                filter=firestore.FieldFilter(
                    "status", "in", ["completed", "failed"]
                )
            )
            .order_by("created_at", direction=firestore.Query.DESCENDING)
        )
        docs = await query.get()
        results = []

        for doc in docs:
            data = self._format_doc(doc.to_dict())

            if data.get("status") not in ("completed", "failed"):
                continue

            extracted = data.get("extracted_data", {})
            if not search_params:
                results.append(data)
                continue
            is_match = True
            doc_date = str(extracted.get("date") or "").strip()
            for key, target_val in search_params.items():
                if key == "has_tokujiken":
                    if target_val is None or target_val == "":
                        continue
                elif not target_val:
                    continue
                target_val_str = str(target_val).strip()

                # --- status フィルタ（新規追加） ---
                # extracted_data 内ではなく、ドキュメント直下の status フィールドを見る
                # 特自検の有無（Boolean完全一致）
                if key == "has_tokujiken":
                    field_val = extracted.get("has_tokujiken")
                    target_bool = (
                        target_val if isinstance(target_val, bool)
                        else str(target_val).lower() == "true"
                    )
                    if field_val is None:
                        is_match = False
                        break
                    if field_val != target_bool:
                        is_match = False
                        break

                elif key == "status":
                    if str(data.get("status") or "") != target_val_str:
                        is_match = False
                        break

                elif key == "customer_type":
                    field_val = str(extracted.get("customer_type") or "")
                    if field_val != target_val_str:
                        is_match = False
                        break

                elif key == "machine_category":
                    field_val = str(extracted.get("machine_category") or "")
                    if field_val != target_val_str:
                        is_match = False
                        break

                # 新規追加: 作業場所区分（on_site / dispatch）の完全一致フィルタ
                elif key == "repair_location_type":
                    field_val = str(extracted.get("repair_location_type") or "")
                    if field_val != target_val_str:
                        is_match = False
                        break

                elif key == "start_date":
                    if not doc_date or doc_date < target_val_str:
                        is_match = False
                        break
                elif key == "end_date":
                    if not doc_date or doc_date > target_val_str:
                        is_match = False
                        break
                elif key == "part_name":
                    keywords = [kw.lower() for kw in re.split(r'\s+', target_val_str) if kw]
                    internal_parts = extracted.get("parts_list", [])
                    external_data = data.get("external_extracted_data") or {}
                    external_parts = external_data.get("parts_list", []) if isinstance(external_data, dict) else []
                    parts_lists = [internal_parts, external_parts]
                    part_found = False
                    for parts_list in parts_lists:
                        if isinstance(parts_list, list):
                            for part in parts_list:
                                if isinstance(part, dict):
                                    name = str(part.get("part_name") or "").lower()
                                    if any(kw in name for kw in keywords):
                                        part_found = True
                                        break
                        if part_found:
                            break
                    if not part_found:
                        is_match = False
                        break

                # 新規追加: 部品番号での検索（part_nameと同じパターン）
                elif key == "part_no":
                    keywords = [kw.lower() for kw in re.split(r'\s+', target_val_str) if kw]
                    internal_parts = extracted.get("parts_list", [])
                    external_data = data.get("external_extracted_data") or {}
                    external_parts = external_data.get("parts_list", []) if isinstance(external_data, dict) else []
                    parts_lists = [internal_parts, external_parts]
                    part_found = False
                    for parts_list in parts_lists:
                        if isinstance(parts_list, list):
                            for part in parts_list:
                                if isinstance(part, dict):
                                    no = str(part.get("part_no") or "").lower()
                                    if any(kw in no for kw in keywords):
                                        part_found = True
                                        break
                        if part_found:
                            break
                    if not part_found:
                        is_match = False
                        break

                # 新規追加: 部品提供先での検索（part_nameと同じパターン）
                elif key == "supplier":
                    keywords = [kw.lower() for kw in re.split(r'\s+', target_val_str) if kw]
                    parts_list = extracted.get("parts_list", [])
                    part_found = False
                    if isinstance(parts_list, list):
                        for part in parts_list:
                            if isinstance(part, dict):
                                sup = str(part.get("supplier") or "").lower()
                                if any(kw in sup for kw in keywords):
                                    part_found = True
                                    break
                    if not part_found:
                        is_match = False
                        break
                else:
                    field_val = str(extracted.get(key) or "").lower()
                    if key == "date":
                        if target_val_str.lower() not in field_val:
                            is_match = False
                            break
                    else:
                        keywords = [kw.lower() for kw in re.split(r'\s+', target_val_str) if kw]
                        if not any(kw in field_val for kw in keywords):
                            is_match = False
                            break

            if is_match:
                results.append(data)
        return results

    async def update_document(self, doc_id: str, update_data: dict) -> bool:
        """
        指定 IDのドキュメントの内容（extracted_dataなど）を更新する
        """
        doc_ref = self.db.collection("transcriptions").document(doc_id)
        doc = await doc_ref.get()
        if not doc.exists:
            return False

        update_payload = {
            **update_data,
            "updated_at": datetime.now(timezone.utc)
        }
        await doc_ref.update(update_payload)
        return True

    async def delete_document(self, doc_id: str) -> bool:
        """
        指定 IDのドキュメントを削除する
        """
        doc_ref = self.db.collection("transcriptions").document(doc_id)
        doc = await doc_ref.get()
        if not doc.exists:
            return False

        await doc_ref.delete()
        return True


    async def get_machine_category_staff_analytics(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        machine_category: str | None = None,
        machine_name: str | None = None,
        repair_staff: str | None = None,
        customer_type: str | None = None,
        repair_location_type: str | None = None,
        has_tokujiken: bool | None = None,
    ) -> dict:
        """完了済みデータを条件で絞り込み、機械分類・作業者別と表示項目別に集計する。"""
        categories = ["重機", "小物", "車両"]
        grouped = {category: {} for category in categories}

        breakdown_fields = [
            "customer",
            "machine_name",
            "repair_staff",
            "repair_location_type",
        ]
        breakdown_grouped = {field: {} for field in breakdown_fields}
        monthly_counts = {}
        matching_months = set()

        lease_customers = {
            "厚木リース機",
            "相模原リース機",
            "大和リース機",
            "町田リース機",
            "双葉リース機",
        }

        query = self.db.collection("transcriptions").where(
            filter=firestore.FieldFilter("status", "==", "completed")
        )
        docs = await query.get()

        for doc in docs:
            data = doc.to_dict() or {}
            extracted = data.get("extracted_data") or {}
            if not isinstance(extracted, dict):
                continue

            report_date = str(extracted.get("date") or "").strip()
            if not report_date:
                continue
            if start_date and report_date < start_date:
                continue
            if end_date and report_date > end_date:
                continue

            category = str(extracted.get("machine_category") or "").strip()
            machine_name_value = str(extracted.get("machine_name") or "").strip()
            staff = str(extracted.get("repair_staff") or "").strip()

            if machine_category and category != machine_category:
                continue
            if machine_name and machine_name.lower() not in machine_name_value.lower():
                continue
            if repair_staff and staff != repair_staff:
                continue
            if customer_type and extracted.get("customer_type") != customer_type:
                continue
            if repair_location_type and extracted.get("repair_location_type") != repair_location_type:
                continue
            if has_tokujiken is not None and extracted.get("has_tokujiken") is not has_tokujiken:
                continue

            # 月別件数集計（既存の全絞り込み条件を通過した報告書）
            try:
                parsed_date = datetime.strptime(report_date, "%Y-%m-%d")
                if parsed_date.strftime("%Y-%m-%d") == report_date:
                    month = parsed_date.strftime("%Y-%m")
                    monthly_counts[month] = monthly_counts.get(month, 0) + 1
                    matching_months.add(month)
            except ValueError:
                pass

            # 既存の機械分類・作業者別集計
            if category in grouped and staff:
                grouped[category][staff] = grouped[category].get(staff, 0) + 1

            # 得意先名：先方機はまとめ、自社リース機は拠点別
            if extracted.get("customer_type") == "client":
                customer_value = "先方機"
            elif extracted.get("customer_type") == "own_lease":
                customer = str(extracted.get("customer") or "").strip()
                customer_value = customer if customer in lease_customers else "未設定"
            else:
                customer_value = "未設定"

            machine_value = str(extracted.get("machine_name") or "").strip() or "未設定"
            staff_value = staff or "未設定"

            location = extracted.get("repair_location_type")
            if location == "on_site":
                location_value = "通常修理"
            elif location == "dispatch":
                location_value = "出張修理"
            else:
                location_value = "未設定"

            values = {
                "customer": customer_value,
                "machine_name": machine_value,
                "repair_staff": staff_value,
                "repair_location_type": location_value,
            }

            for field, value in values.items():
                breakdown_grouped[field][value] = (
                    breakdown_grouped[field].get(value, 0) + 1
                )

        result = {}
        for category in categories:
            staff_counts = grouped[category]
            total = sum(staff_counts.values())
            result[category] = {
                "total": total,
                "staff": [
                    {
                        "name": name,
                        "count": count,
                        "percentage": round(count / total * 100, 1) if total else 0,
                    }
                    for name, count in sorted(
                        staff_counts.items(),
                        key=lambda item: (-item[1], item[0]),
                    )
                ],
            }

        breakdown = {}
        for field, counts in breakdown_grouped.items():
            total = sum(counts.values())
            breakdown[field] = {
                "total": total,
                "items": [
                    {
                        "name": name,
                        "count": count,
                        "percentage": round(count / total * 100, 1) if total else 0,
                    }
                    for name, count in sorted(
                        counts.items(),
                        key=lambda item: (-item[1], item[0]),
                    )
                ],
            }

        result["breakdown"] = breakdown

        # 指定期間、または該当データの最古から最新までの月を作成
        start_month = start_date[:7] if start_date else (
            min(matching_months) if matching_months else None
        )
        end_month = end_date[:7] if end_date else (
            max(matching_months) if matching_months else None
        )

        # データがない場合でも、指定された期間の0件の月を表示する
        if not start_month and end_month:
            start_month = end_month
        if not end_month and start_month:
            end_month = start_month

        monthly_reports = []
        if start_month and end_month:
            current = datetime.strptime(start_month, "%Y-%m")
            last = datetime.strptime(end_month, "%Y-%m")

            while current <= last:
                month = current.strftime("%Y-%m")
                monthly_reports.append({
                    "month": month,
                    "count": monthly_counts.get(month, 0),
                })

                if current.month == 12:
                    current = current.replace(year=current.year + 1, month=1)
                else:
                    current = current.replace(month=current.month + 1)

        result["monthly_reports"] = monthly_reports
        return result


    async def get_detailed_analytics(
        self,
        aggregation_type: str,
        start_date: str | None = None,
        end_date: str | None = None,
        customer: str | None = None,
        machine_name: str | None = None,
        management_no: str | None = None,
        site_filter: str | None = None,
        repair_staff: str | None = None,
        supplier: str | None = None,
        parts_offset: int = 0,
        parts_limit: int = 10,
    ) -> dict:
        """共通条件で絞り込み、作業者別または仕入先別に集計する。"""

        def parse_number(value):
            if value is None:
                return None
            text = str(value).replace(",", "").replace("¥", "").strip()
            if not text:
                return None
            try:
                return float(text)
            except (TypeError, ValueError):
                return None

        query = self.db.collection("transcriptions").where(
            filter=firestore.FieldFilter("status", "==", "completed")
        )
        docs = await query.get()

        report_count = 0
        work_time_minutes = 0
        own_lease_work_time_minutes = 0
        client_work_time_minutes = 0
        travel_time_minutes = 0
        indirect_travel_report_count = 0
        machine_category_counts = {
            "重機": 0,
            "小物": 0,
            "車両": 0,
        }
        part_row_count = 0
        amount_total = 0.0
        uncalculable_part_row_count = 0
        supplier_names = set()
        top_parts = []

        for doc in docs:
            data = doc.to_dict() or {}
            extracted = data.get("extracted_data") or {}
            if not isinstance(extracted, dict):
                continue

            report_date = str(extracted.get("date") or "").strip()
            if not report_date:
                continue
            if start_date and report_date < start_date:
                continue
            if end_date and report_date > end_date:
                continue

            # 得意先：リース拠点は完全一致、先方機は customer_type で判定
            if customer:
                if customer == "先方機":
                    if extracted.get("customer_type") != "client":
                        continue
                elif str(extracted.get("customer") or "").strip() != customer:
                    continue

            # 機械名・管理番号：部分一致（大文字小文字を区別しない）
            machine_value = str(extracted.get("machine_name") or "")
            if machine_name and machine_name.casefold() not in machine_value.casefold():
                continue

            management_value = str(extracted.get("management_no") or "")
            if management_no and management_no.casefold() not in management_value.casefold():
                continue

            # 現場名：出張修理だけは repair_location_type で判定
            if site_filter:
                if site_filter == "出張修理":
                    if extracted.get("repair_location_type") != "dispatch":
                        continue
                else:
                    site_name = str(extracted.get("site_name") or "")
                    if site_filter.casefold() not in site_name.casefold():
                        continue

            if aggregation_type == "staff":
                if str(extracted.get("repair_staff") or "").strip() != repair_staff:
                    continue

                report_count += 1

                report_work_time = int(parse_number(
                    extracted.get("work_time_minutes")
                ) or 0)
                report_travel_time = int(parse_number(
                    extracted.get("travel_time_minutes")
                ) or 0)

                work_time_minutes += report_work_time
                travel_time_minutes += report_travel_time

                customer_type = extracted.get("customer_type")
                if customer_type == "own_lease":
                    own_lease_work_time_minutes += report_work_time
                elif customer_type == "client":
                    client_work_time_minutes += report_work_time

                if report_travel_time > 0:
                    indirect_travel_report_count += 1

                machine_category = extracted.get("machine_category")
                if machine_category in machine_category_counts:
                    machine_category_counts[machine_category] += 1

            elif aggregation_type == "supplier":
                parts = extracted.get("parts_list") or []
                if not isinstance(parts, list):
                    continue

                supplier_parts = []
                for part in parts:
                    if not isinstance(part, dict):
                        continue

                    supplier_name = str(part.get("supplier") or "").strip()
                    if supplier.casefold() in supplier_name.casefold():
                        supplier_parts.append(part)
                        if supplier_name:
                            supplier_names.add(supplier_name)

                if not supplier_parts:
                    continue

                # 1報告書に一致部品が複数あっても報告書件数は1件
                report_count += 1

                for part in supplier_parts:
                    part_row_count += 1
                    unit_price = parse_number(part.get("purchase_amount"))
                    quantity = parse_number(part.get("quantity"))

                    if unit_price is None or quantity is None:
                        uncalculable_part_row_count += 1

                    if unit_price is not None:
                        top_parts.append({
                            "part_name": part.get("part_name"),
                            "purchase_amount": unit_price,
                            "date": report_date,
                            "machine_name": extracted.get("machine_name"),
                            "management_no": extracted.get("management_no"),
                            "customer_type": extracted.get("customer_type"),
                            "part_no": part.get("part_no"),
                        })

                    if unit_price is not None and quantity is not None:
                        amount_total += unit_price * quantity

        if aggregation_type == "staff":
            return {
                "aggregation_type": "staff",
                "report_count": report_count,
                "work_time_minutes": work_time_minutes,
                "own_lease_work_time_minutes": own_lease_work_time_minutes,
                "client_work_time_minutes": client_work_time_minutes,
                "travel_time_minutes": travel_time_minutes,
                "indirect_travel_report_count": indirect_travel_report_count,
                "machine_category_breakdown": machine_category_counts,
                "total_time_minutes": work_time_minutes + travel_time_minutes,
            }

        top_parts.sort(
            key=lambda item: (
                -item["purchase_amount"],
                str(item.get("date") or ""),
                str(item.get("part_name") or ""),
                str(item.get("part_no") or ""),
            )
        )

        parts_offset = max(0, parts_offset)
        parts_limit = max(1, parts_limit)
        paged_parts = top_parts[parts_offset:parts_offset + parts_limit]

        return {
            "aggregation_type": "supplier",
            "report_count": report_count,
            "part_row_count": part_row_count,
            "amount_total": round(amount_total, 2),
            "uncalculable_part_row_count": uncalculable_part_row_count,
            "supplier_names": sorted(supplier_names),
            "top_parts": paged_parts,
            "parts_offset": parts_offset,
            "has_more_parts": parts_offset + parts_limit < len(top_parts),
        }



firestore_service = FirestoreService()
