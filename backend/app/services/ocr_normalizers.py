"""
Geminiの解析結果に対する、Python側の正規化・クリーニング処理。
プロンプトの指示だけでは完全に安定しない項目を、ここで確実に補正する。
"""

import logging
import unicodedata
from app.services.master_data import lookup_machine_name, lookup_machine_category, get_staff_names, get_staff_offices
import re
import difflib
from typing import Optional
from app.known_names import KNOWN_LEASE_NAMES, KNOWN_SUPPLIER_NAMES, IN_HOUSE_SITE_KEYWORDS, BRANCH_OFFICES


def parse_time_to_minutes(time_str: Optional[str]) -> Optional[int]:
    """
    "1H30M", "30M", "2H0M", "2H" のような時間表記を分単位の整数に変換する。
    H(時間)・M(分)を文字列内のどこにあっても個別に検索するので、
    どちらか一方が欠けている表記でも解釈できる。
    """
    if not time_str:
        return None

    hour_match = re.search(r'(\d+)\s*[Hh]', time_str)
    minute_match = re.search(r'(\d+)\s*[Mm]', time_str)

    if not hour_match and not minute_match:
        return None

    hours = int(hour_match.group(1)) if hour_match else 0
    minutes = int(minute_match.group(1)) if minute_match else 0
    return hours * 60 + minutes


def clean_quantity(value: Optional[str]) -> Optional[str]:
    """
    "7ℓ", "7L", "7l" のような個数表記から、末尾に付く単位を取り除き数字のみを残す。
    数字が見つからない場合は元の値をそのまま返す（想定外フォーマットを握りつぶさないため）。
    """
    if not value:
        return value
    match = re.match(r'\s*([\d,.]+)', str(value))
    return match.group(1) if match else value


def clean_purchase_amount(value: Optional[str]) -> Optional[str]:
    """
    "×190 1330" のような「×単価 合計」表記から単価側のみを取り出す。
    ×が無い場合は元の値をそのまま返す。
    """
    if not value:
        return value
    match = re.search(r'[×x]\s*([\d,.]+)', str(value))
    return match.group(1) if match else value


def fill_down_supplier(parts_list: list) -> list:
    """
    supplierが空欄（None/空文字）の行に対して、直前に実際の値があった行のsupplierを補完する。
    「〃」「↓」等の記号によって上の段の値を継承する表記を、Geminiが読み落とした場合の保険。
    部品提供先が空欄になることは運用上ほぼ無いため、この補完を適用する。
    """
    last_value = None
    for part in parts_list:
        if not isinstance(part, dict):
            continue
        current = part.get("supplier")
        if current:
            last_value = current
        elif last_value:
            part["supplier"] = last_value
    return parts_list


def normalize_customer(value: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """
    customerの値を既知の自社リース機名リストと比較し、近似していれば正式名称に補正する。
    戻り値: (正規化後のcustomer, customer_type)
    customer_typeは 'own_lease'（自社リース機）または 'client'（先方企業）。
    """
    if not value:
        return value, None

    value = value.strip()

    if value in KNOWN_LEASE_NAMES:
        return value, "own_lease"

    matches = difflib.get_close_matches(value, KNOWN_LEASE_NAMES, n=1, cutoff=0.6)
    if matches:
        return matches[0], "own_lease"

    if "リース機" in value or "リース器" in value:
        return value, "own_lease"

    return value, "client"


def normalize_supplier(value: Optional[str]) -> Optional[str]:
    """
    supplierの値を既知の業者名リストと比較し、近似していれば正式名称に補正する。
    リストに近似する業者が無い場合は、元の値をそのまま返す
    （未知の新規業者名を誤って別の業者名に変換してしまわないため）。
    """
    if not value:
        return value

    value = value.strip()

    if value in KNOWN_SUPPLIER_NAMES:
        return value

    matches = difflib.get_close_matches(value, KNOWN_SUPPLIER_NAMES, n=1, cutoff=0.6)
    if matches:
        return matches[0]

    return value


def apply_all_normalizations(extracted: dict) -> dict:
    """
    Geminiの解析結果(extracted_data)に対して、上記の正規化・クリーニングを
    まとめて適用するエントリポイント。gemini_service.py側から1回呼ぶだけでよい。
    """
    if not isinstance(extracted, dict):
        return extracted

    extracted["work_time_minutes"] = parse_time_to_minutes(extracted.get("work_time"))
    extracted["travel_time_minutes"] = parse_time_to_minutes(extracted.get("travel_time"))
    # 修理内容に「特自検」または「特定自主点検」が含まれるか判定
    repair_summary = extracted.get("repair_summary") or ""
    extracted["has_tokujiken"] = (
        "特自検" in repair_summary or "特定自主点検" in repair_summary
    )

    normalized_customer, customer_type = normalize_customer(extracted.get("customer"))
    extracted["customer"] = normalized_customer
    extracted["customer_type"] = customer_type
    extracted["machine_name"] = resolve_machine_name(
        extracted.get("management_no"), extracted.get("machine_name")
    )
    extracted["machine_category"] = lookup_machine_category(
        extracted.get("management_no")
    )
    extracted["repair_staff"] = normalize_staff(extracted.get("repair_staff"))
    extracted["repair_location_type"] = classify_repair_location(extracted.get("site_name"))
    extracted = apply_staff_office_rule(extracted)   # 担当者の所属で上書き（現場名の判定より後）

    parts_list = extracted.get("parts_list", [])
    if isinstance(parts_list, list):
        for part in parts_list:
            if isinstance(part, dict):
                part["quantity"] = clean_quantity(part.get("quantity"))
                part["purchase_amount"] = clean_purchase_amount(part.get("purchase_amount"))

        parts_list = reconcile_quantity_with_line_total(parts_list)
        parts_list = clear_numeric_supplier(parts_list)             # ← 追加
        parts_list = fill_down_supplier(parts_list)

        for part in parts_list:
            if isinstance(part, dict):
                part["supplier"] = normalize_supplier(part.get("supplier"))
        
        # 合計はGeminiの暗算ではなく、統合後のリストからPython側で確定させる
        calculated = calculate_parts_total(parts_list, "purchase_amount")
        if calculated is not None:
            extracted["total_purchase_amount"] = calculated
                
        extracted["parts_list"] = parts_list

    return extracted
    
def classify_repair_location(site_name: Optional[str]) -> Optional[str]:
    """
    site_name（現場名）に自社拠点を示すキーワード（工場、第2、第2置場、第3、
    第3置場、営業所、(営) 等）が含まれていれば 'on_site'（通常修理）、
    含まれていなければ 'dispatch'（出張修理）と判定する。
    site_nameが空の場合はNoneを返す（判定不能）。
    """
    if not site_name:
        return None

    for keyword in IN_HOUSE_SITE_KEYWORDS:
        if keyword in site_name:
            return "on_site"

    return "dispatch"

def to_number(value: Optional[str]) -> Optional[float]:
    """'1,330' や '¥1330' を数値に変換。変換できなければNone"""
    if not value:
        return None
    try:
        return float(str(value).replace(",", "").replace("¥", "").strip())
    except ValueError:
        return None


def calculate_parts_total(parts_list: list, amount_key: str) -> Optional[str]:
    """
    全ページ統合後のparts_listから（個数 × 金額）の合計を計算する。
    金額が入っている行の個数が読めない場合は、誤った合計を出さないようNoneを返す
    （その場合はGeminiの値をそのまま残す）。
    """
    total = 0.0
    counted = 0
    for part in parts_list:
        if not isinstance(part, dict):
            continue
        amt = to_number(part.get(amount_key))
        if amt is None:
            continue  # 金額なしの行（請求金額が未記入など）は集計対象外
        qty = to_number(part.get("quantity"))
        if qty is None:
            return None
        total += qty * amt
        counted += 1
    return str(round(total)) if counted > 0 else None
    
def clear_numeric_supplier(parts_list: list) -> list:
    """数字だけの部品提供先（発注番号の誤読）は空欄にする。後続のfill_down_supplierが直前の業者名で補完する。"""
    for part in parts_list:
        if isinstance(part, dict):
            sup = part.get("supplier")
            if sup and re.fullmatch(r"[\d\-\s]+", str(sup)):
                part["supplier"] = None
    return parts_list

def reconcile_quantity_with_line_total(parts_list: list) -> list:
    """
    仕入金額欄が「×単価 合計」の2段表記の行について、合計 ÷ 単価 から個数を逆算し、
    読み取った個数が合計と合わない場合は逆算した個数を採用する。
    単価（purchase_amount）も、×の直後の数字で確定させる。
    """
    for part in parts_list:
        if not isinstance(part, dict):
            continue
        raw = part.get("purchase_amount_raw")
        if not raw:
            continue
        m = re.search(r'[×xX]\s*([\d,.]+)\s+([\d,.]+)', str(raw))
        if not m:
            continue
        unit = to_number(m.group(1))
        total = to_number(m.group(2))
        if not unit or not total:
            continue

        part["purchase_amount"] = m.group(1).replace(",", "")

        derived_qty = round(total / unit, 1)
        # 逆算した個数で合計が再現できない（割り切れない）場合は、誤読とみなして触らない
        if abs(derived_qty * unit - total) > 1:
            continue
        qty = to_number(part.get("quantity"))
        # 1円以内の差は端数（1.5L × 385円 = 577.5 → 578 など）なので、読み取った個数を信頼する
        if qty is None or abs(qty * unit - total) > 1:
            part["quantity"] = str(int(derived_qty)) if derived_qty == int(derived_qty) else str(derived_qty)
    return parts_list

def resolve_machine_name(management_no: Optional[str], read_name: Optional[str]) -> Optional[str]:
    """管理番号が一覧（完全一致または範囲）にあれば、その機械名を採用する。無ければ読み取った機械名を使う。"""
    name = lookup_machine_name(management_no)
    if name:
        return name
    if management_no:
        logging.info(f"[master] 管理番号 {management_no} は一覧にありません。読み取った機械名を使用: {read_name}")
    return read_name

def apply_staff_office_rule(extracted: dict) -> dict:
    """
    営業所所属の担当者は、出張費作業時間が未入力または0分の場合、
    現場名を所属営業所にして通常修理に固定する。
    出張費作業時間が0分以外なら、現場名による通常の判定を維持する。
    """
    staff = extracted.get("repair_staff")
    office = get_staff_offices().get(staff) if staff else None
    travel_time_minutes = extracted.get("travel_time_minutes")

    if office in BRANCH_OFFICES and travel_time_minutes in (None, 0):
        extracted["site_name"] = f"{office}営業所"
        extracted["repair_location_type"] = "on_site"

    return extracted

def normalize_staff(value: Optional[str]) -> Optional[str]:
    """
    読み取った担当者名を、担当者リストの名前に補正する。
    1) 完全一致  2) リストの名前が含まれている
    3) 文字が近い名前が1つに絞れる場合
    どれにも当てはまらない場合は、新しい担当者の可能性があるので読み取った値をそのまま返す。
    """
    if not value:
        return value
    names = get_staff_names()
    if not names:
        return value

    v = re.sub(r"\s", "", unicodedata.normalize("NFKC", str(value)))
    if v in names:
        return v

    contained = [n for n in names if n in v]
    if len(contained) == 1:
        return contained[0]

    scored = sorted(
        ((difflib.SequenceMatcher(None, v, n).ratio(), n) for n in names), reverse=True
    )
    best_score, best_name = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0
    # 同点の候補が複数ある場合は、間違った人に当てはめないよう補正しない
    if best_score >= 0.5 and best_score > second_score:
        return best_name
    return value
