"""
帳票種類と外部会社の発行元を識別するプロンプト。
既存の社内修理報告書OCRとは独立して管理する。
"""


def build_company_identification_prompt() -> str:
    return """
添付されたPDF帳票を確認し、帳票の種類と発行元会社名を判定してください。

【1. 帳票種類の判定】
次のいずれかを必ず選んでください。

- internal_report:
  当社で使用している社内修理報告書・修理作業報告書
- external_document:
  外部の会社が発行した請求書、納品書、作業報告書、見積書など
- unknown:
  上記のどちらか判定できない場合

【2. 発行元会社名の抽出】
external_document の場合だけ、帳票を発行・作成した会社名を抽出してください。

【最重要ルール】
- 得意先名、請求先名、納品先名、注文者名、作業場所の会社名と混同しないでください。
- 帳票の上部、右上、ヘッダー、会社情報欄、住所・電話番号の付近を確認してください。
- 「発行元」「発行者」「会社名」などの表記を手掛かりにしてください。
- 法人格（株式会社、有限会社など）が確認できる場合は省略しないでください。
- 会社名だけを抽出し、住所、電話番号、担当者名などは含めないでください。
- 複数の会社名がある場合は、帳票の発行元と判断できる会社だけを選んでください。
- 発行元を特定できない場合は null にしてください。
- 推測で会社名を作らないでください。

【出力ルール】
- internal_report の場合、company_name は null。
- unknown の場合、company_name は null。
- external_document の場合、判読できなければ company_name は null。
- document_type は必ず指定された3種類のいずれかにしてください。

出力は指定されたJSONスキーマに従ってください。
"""


def build_external_ocr_prompt(company: dict) -> str:
    company_name = company.get("name", "")
    company_instruction = company.get("ocr_prompt", "")

    return f"""
あなたは外部会社が発行した帳票を読み取るOCRシステムです。

【発行元会社】
{company_name}

【抽出する重要項目】
- date: 帳票の日付。可能ならYYYY-MM-DD形式
- customer: 得意先名・請求先名
- customer_type: 自社リース機ならown_lease、それ以外はclient。不明ならnull
- machine_name: 機械名
- parts_list: 部品明細
  - part_name: 部品名
  - part_no: 部品番号
  - quantity: 数量
  - unit_price: 単価
  - amount: 部品ごとの金額
- total_amount: 消費税込みの合計金額
- tax_amount: 消費税額

【できれば抽出する項目】
- delivery_date: 納品日
- management_no: 管理番号
- site_name: 現場名
- other_notes: 備考・特記事項

【読み取りルール】
- 印字・手書きの内容を正確に読み取ってください。
- 読み取れない項目は推測せずnullにしてください。
- 数量、単価、金額を混同しないでください。
- 部品明細は省略せず、記載された行をすべて抽出してください。
- 合計金額は帳票に記載された値を優先し、独自に計算しないでください。
- 発行元会社名を得意先名と混同しないでください。
- raw_textには帳票の内容を読み取り順に記載してください。

【会社別の追加指示】
{company_instruction}

出力は指定されたJSONスキーマに従ってください。
"""
