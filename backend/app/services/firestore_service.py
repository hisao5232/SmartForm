from google.cloud import firestore
from datetime import datetime, timezone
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
        return doc_dict

    async def get_task_document(self, task_id: str) -> dict | None:
        """task_idに対応するFirestoreドキュメントを取得"""
        doc_ref = self.db.collection("transcriptions").document(task_id)
        doc = await doc_ref.get()
        if not doc.exists:
            return None
        return self._format_doc(doc.to_dict())

    async def save_transcription(
        self, task_id: str, filename: str, result_json: dict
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
        await doc_ref.set(data)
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
        await doc_ref.set(data)
        return task_id

    async def get_documents(self, limit: int = 20) -> list:
        """
        保存済みドキュメント一覧を最新順で取得
        """
        query = self.db.collection("transcriptions").order_by(
            "created_at", direction=firestore.Query.DESCENDING
        ).limit(limit)
        docs = await query.get()
        return [self._format_doc(doc.to_dict()) for doc in docs]

    async def search_documents(self, search_params: dict) -> list:
        """
        指定された複数のパラメータで AND 判定（検索項目間）、部分一致検索、日付範囲指定を実施。
        テキスト項目（機械名、部品名等）の内部は全角・半角スペース区切りで OR（いずれかに一致）判定。
        status を指定した場合、完全一致でそのステータス（completed / failed）のみに絞り込む。
        """
        docs = await self.db.collection("transcriptions").order_by(
            "created_at", direction=firestore.Query.DESCENDING
        ).get()
        results = []
        for doc in docs:
            data = self._format_doc(doc.to_dict())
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
                    parts_list = extracted.get("parts_list", [])
                    part_found = False
                    if isinstance(parts_list, list):
                        for part in parts_list:
                            if isinstance(part, dict):
                                name = str(part.get("part_name") or "").lower()
                                if any(kw in name for kw in keywords):
                                    part_found = True
                                    break
                    if not part_found:
                        is_match = False
                        break

                # 新規追加: 部品番号での検索（part_nameと同じパターン）
                elif key == "part_no":
                    keywords = [kw.lower() for kw in re.split(r'\s+', target_val_str) if kw]
                    parts_list = extracted.get("parts_list", [])
                    part_found = False
                    if isinstance(parts_list, list):
                        for part in parts_list:
                            if isinstance(part, dict):
                                no = str(part.get("part_no") or "").lower()
                                if any(kw in no for kw in keywords):
                                    part_found = True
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


firestore_service = FirestoreService()
