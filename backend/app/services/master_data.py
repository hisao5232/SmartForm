"""
GitHubに上げない社内マスターデータ（管理番号→機械名・機械分類、担当者名）の読み込み。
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
EXTERNAL_COMPANIES_JSON_PATH = Path("/secrets/external_companies/external_companies.json")

VALID_MACHINE_CATEGORIES = {"重機", "小物", "車両"}

def normalize_key(value) -> str:
    """全角→半角にし、空白とハイフンを除いた比較用キーにする。"""
    if value is None:
        return ""
    s = unicodedata.normalize("NFKC", str(value))
    return re.sub(r"[\s\-]", "", s).upper()

def _load_json(filename: str, default):
    paths = {
        "machines.json": MACHINES_JSON_PATH,
        "staff.json": STAFF_JSON_PATH,
        "external_companies.json": EXTERNAL_COMPANIES_JSON_PATH,
    }
    path = paths.get(filename)
    if path is None:
        raise ValueError(f"未対応のマスターファイルです: {filename}")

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
    """(完全一致の辞書, 範囲のリスト) を返す。"""

    raw = _load_json("machines.json", {})
    if not isinstance(raw, dict):
        raw = {}

    if "ranges" in raw or "exact" in raw:
        exact_raw = raw.get("exact", {})
        ranges_raw = raw.get("ranges", [])
    else:
        exact_raw, ranges_raw = raw, []

    if not isinstance(exact_raw, dict):
        exact_raw = {}
    if not isinstance(ranges_raw, list):
        ranges_raw = []

    exact = {}
    for key, value in exact_raw.items():
        normalized_key = normalize_key(key)
        if isinstance(value, dict):
            name = str(value.get("name", "")).strip()
            category = value.get("category")
        else:
            name = str(value).strip()
            category = None

        exact[normalized_key] = {
            "name": name,
            "category": category if category in VALID_MACHINE_CATEGORIES else None,
        }

    ranges = []
    for item in ranges_raw:
        try:
            start = normalize_key(item["from"])
            end = normalize_key(item["to"])
            name = str(item["name"]).strip()
            category = item.get("category")

            if not start or not end or not name:
                raise ValueError("管理番号または機械名が空です")

            if category not in VALID_MACHINE_CATEGORIES:
                category = None

            # 数字だけの範囲は数値として比較する
            if start.isdigit() and end.isdigit():
                ranges.append(("numeric", int(start), int(end), name, category))
            else:
                # 英数字の範囲は同じ桁数・形式の場合のみ比較する
                if len(start) != len(end) or not start.isalnum() or not end.isalnum():
                    raise ValueError("英数字範囲の形式が不正です")
                if not start.isdigit() and not end.isdigit():
                    match_start = re.fullmatch(r'([A-Z0-9]*[A-Z])([0-9]+)', start)
                    match_end = re.fullmatch(r'([A-Z0-9]*[A-Z])([0-9]+)', end)
                    if not match_start or not match_end:
                        raise ValueError("英数字範囲の形式が不正です")
                    if match_start.group(1) != match_end.group(1):
                        raise ValueError("英数字範囲の接頭辞が一致しません")
                    if len(match_start.group(2)) != len(match_end.group(2)):
                        raise ValueError("数字部分の桁数が一致しません")
                    prefix = match_start.group(1)
                    start_num = int(match_start.group(2))
                    end_num = int(match_end.group(2))
                    ranges.append(("alphanumeric", prefix, start_num, end_num, name, category))
                else:
                    raise ValueError("開始・終了の形式が一致しません")

        except (KeyError, TypeError, ValueError, AttributeError) as e:
            logging.error(f"[master] machines.json の ranges に不正な行があります: {item} ({e})")

    logging.info(f"[master] machines loaded: exact={len(exact)}, ranges={len(ranges)}")
    return exact, tuple(ranges)

def _lookup_machine(management_no):
    key = normalize_key(management_no)
    if not key:
        return None

    exact, ranges = get_machine_master()

    if key in exact:
        return exact[key]

    for item in ranges:
        if item[0] == "numeric":
            _, start, end, name, category = item
            if key.isdigit() and start <= int(key) <= end:
                return {"name": name, "category": category}

        elif item[0] == "alphanumeric":
            _, prefix, start_num, end_num, name, category = item
            if key.startswith(prefix):
                suffix = key[len(prefix):]
                if suffix.isdigit() and start_num <= int(suffix) <= end_num:
                    return {"name": name, "category": category}

    return None

def lookup_machine_name(management_no) -> Optional[str]:
    """管理番号から機械名を取得する。"""
    result = _lookup_machine(management_no)
    return result.get("name") if result else None

def lookup_machine_category(management_no) -> Optional[str]:
    """管理番号から機械分類（重機・小物・車両）を取得する。"""
    result = _lookup_machine(management_no)
    return result.get("category") if result else None

@lru_cache(maxsize=1)
def get_staff_offices() -> dict:
    """担当者名 → 所属を返す。"""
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


@lru_cache(maxsize=1)
def get_external_companies() -> tuple:
    """外部会社マスターを読み込み、会社情報のタプルを返す。"""
    raw = _load_json("external_companies.json", {"companies": []})
    if not isinstance(raw, dict):
        raw = {}

    companies_raw = raw.get("companies", [])
    if not isinstance(companies_raw, list):
        companies_raw = []

    companies = []
    for item in companies_raw:
        if not isinstance(item, dict):
            continue

        company_id = str(item.get("id", "")).strip()
        name = str(item.get("name", "")).strip()
        aliases_raw = item.get("aliases", [])

        if not company_id or not name:
            continue

        if not isinstance(aliases_raw, list):
            aliases_raw = []

        aliases = tuple(
            str(alias).strip()
            for alias in aliases_raw
            if alias is not None and str(alias).strip()
        )

        ocr_prompt = item.get("ocr_prompt")
        if not isinstance(ocr_prompt, str):
            ocr_prompt = ""
        ocr_prompt = ocr_prompt.strip()

        companies.append({
            "id": company_id,
            "name": name,
            "aliases": aliases,
            "ocr_prompt": ocr_prompt,
        })

    logging.info(f"[master] external companies loaded: {len(companies)}")
    return tuple(companies)


def match_external_company(company_name: str) -> dict:
    """読み取った会社名を照合し、一致状態と会社情報を返す。"""
    key = normalize_key(company_name)

    if not key:
        return {"status": "unreadable", "company": None}

    matches = {}
    for company in get_external_companies():
        names = (company["name"], *company["aliases"])
        if any(normalize_key(name) == key for name in names):
            matches[company["id"]] = company

    if len(matches) == 1:
        return {
            "status": "matched",
            "company": next(iter(matches.values())),
        }

    if len(matches) > 1:
        return {"status": "ambiguous", "company": None}

    return {"status": "not_found", "company": None}

def get_staff_names() -> tuple:
    return tuple(get_staff_offices().keys())
