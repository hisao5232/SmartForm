import unittest
from unittest.mock import patch, MagicMock
from unittest import mock

from google.cloud import firestore, storage, tasks_v2

# テスト時は実際のFirestore認証を行わない
with mock.patch.object(firestore, "AsyncClient", return_value=MagicMock()), \
     mock.patch.object(storage, "Client", return_value=MagicMock()), \
     mock.patch.object(tasks_v2, "CloudTasksClient", return_value=MagicMock()):
    from app.routers.ocr import get_staff_list

from fastapi import HTTPException


class TestStaffAPI(unittest.IsolatedAsyncioTestCase):

    @patch("app.routers.ocr.get_staff_names")
    async def test_staff_list_is_sorted(self, mock_get_staff_names):
        mock_get_staff_names.return_value = ("鈴木", "田中", "佐藤")

        result = await get_staff_list(current_user={"uid": "test-user"})

        self.assertEqual(result["staff"], ["佐藤", "田中", "鈴木"])

    @patch("app.routers.ocr.get_staff_names")
    async def test_empty_staff_list(self, mock_get_staff_names):
        mock_get_staff_names.return_value = ()

        result = await get_staff_list(current_user={"uid": "test-user"})

        self.assertEqual(result["staff"], [])

    @patch("app.routers.ocr.get_staff_names")
    async def test_master_error_returns_500(self, mock_get_staff_names):
        mock_get_staff_names.side_effect = RuntimeError("master error")

        with self.assertRaises(HTTPException) as context:
            await get_staff_list(current_user={"uid": "test-user"})

        self.assertEqual(context.exception.status_code, 500)


if __name__ == "__main__":
    unittest.main()
