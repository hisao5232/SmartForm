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
from typing import Optional

MACHINES_JSON_PATH = Path("/secrets/machines/machines.json")
STAFF_JSON_PATH = Path("/secrets/staff/staff.json")

def normalize_key(value) -> str:
    """全角→半角にし、空白とハイフンを除いた比較用のキーにする（'６８３４５' → '68345'）"""
    if value is None:
        return ""
    s = unicodedata.normalize("NFKC", str(value))
    return re.sub(r"[\s\-]", "", s)


def _load_json(filename: str, default):
    path = MACHINES_JSON_PATH if filename == "machines.json" else STAFF_JSON_PATH
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logging.warning(f"[master] {filename} が見つかりません（補正なしで続行）: {path}")
    except json.JSONDecodeError as e:
        logging.error(f"[master] {filename} のJSONが不正です（補正なしで続行）: {e}")
    return default

@lru_cache(maxsize=1)
def get_machine_master() -> tuple:
    """(完全一致の辞書, 範囲のリスト) を返す。範囲は (開始, 終了, 機械名) で、両端を含む。"""
    raw = _load_json("machines.json", {})
    if not isinstance(raw, dict):
        raw = {}

    if "ranges" in raw or "exact" in raw:
        exact_raw = raw.get("exact", {})
        ranges_raw = raw.get("ranges", [])
    else:  # 従来の形式（管理番号→機械名だけの辞書）
        exact_raw, ranges_raw = raw, []
    if not isinstance(exact_raw, dict):
        exact_raw = {}
    if not isinstance(ranges_raw, list):
        ranges_raw = []

    exact = {normalize_key(k): str(v).strip() for k, v in exact_raw.items()}
    ranges = []
    for r in ranges_raw:
        try:
            ranges.append((int(r["from"]), int(r["to"]), str(r["name"]).strip()))
        except (KeyError, TypeError, ValueError):
            logging.error(f"[master] machines.json の ranges に不正な行があります: {r}")
    logging.info(f"[master] machines loaded: exact={len(exact)}, ranges={len(ranges)}")
    return exact, tuple(ranges)


def lookup_machine_name(management_no) -> Optional[str]:
    """管理番号から機械名を引く。完全一致を先に探し、無ければ範囲で探す。見つからなければNone。"""
    key = normalize_key(management_no)
    if not key:
        return None
    exact, ranges = get_machine_master()
    if key in exact:
        return exact[key]
    if key.isdigit():
        n = int(key)
        for lo, hi, name in ranges:
            if lo <= n <= hi:
                return name
    return None


@lru_cache(maxsize=1)
def get_staff_offices() -> dict:
    """担当者名 → 所属（工場/大和/町田/厚木/相模原）。所属が未設定ならNone。"""
    raw = _load_json("staff.json", [])
    if not isinstance(raw, list):
        raw = []
    staff = {}
    for item in raw:
        if isinstance(item, str):
            name, office = item.strip(), None
        elif isinstance(item, dict):
            name = str(item.get("name", "")).strip()
            office = str(item.get("office", "")).strip() or None
        else:
            continue
        if name:
            staff[name] = office
    logging.info(f"[master] staff loaded: {len(staff)}")
    return staff


def get_staff_names() -> tuple:
    return tuple(get_staff_offices().keys())
    