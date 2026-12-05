"""
GitHubに上げない社内マスターデータ（管理番号→機械名、担当者名）の読み込み。
実データは app/private/ に置く（.gitignore済み）。
ファイルが無い・壊れている場合も、空のデータとして動き続ける（OCR自体は止めない）。
"""

import json
import logging
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

PRIVATE_DIR = Path(__file__).resolve().parent.parent / "private"


def normalize_key(value) -> str:
    """全角→半角にし、空白とハイフンを除いた比較用のキーにする（'６８３４５' → '68345'）"""
    if value is None:
        return ""
    s = unicodedata.normalize("NFKC", str(value))
    return re.sub(r"[\s\-]", "", s)


def _load_json(filename: str, default):
    path = PRIVATE_DIR / filename
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logging.warning(f"[master] {filename} が見つかりません（補正なしで続行）: {path}")
    except json.JSONDecodeError as e:
        logging.error(f"[master] {filename} のJSONが不正です（補正なしで続行）: {e}")
    return default


# lru_cache: 最初に使われたときに1回だけ読み込む。
# （モジュールのimport時に読むと、main.pyのlogging設定より前になり、INFOログが出ないため）
@lru_cache(maxsize=1)
def get_machine_map() -> dict:
    raw = _load_json("machines.json", {})
    if not isinstance(raw, dict):
        raw = {}
    machine_map = {normalize_key(k): str(v).strip() for k, v in raw.items()}
    logging.info(f"[master] machines loaded: {len(machine_map)}")
    return machine_map


@lru_cache(maxsize=1)
def get_staff_names() -> tuple:
    raw = _load_json("staff.json", [])
    if not isinstance(raw, list):
        raw = []
    names = tuple(str(n).strip() for n in raw if str(n).strip())
    logging.info(f"[master] staff loaded: {len(names)}")
    return names
    