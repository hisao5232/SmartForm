import json

import pytest

from app.services import master_data


@pytest.fixture
def external_company_master(tmp_path, monkeypatch):
    master_path = tmp_path / "external_companies.json"
    master_path.write_text(
        json.dumps(
            {
                "companies": [
                    {
                        "id": "nakamura_tire",
                        "name": "有限会社ナカムラタイヤ",
                        "aliases": [
                            "（有）ナカムラタイヤ",
                            "ナカムラタイヤ",
                        ],
                    },
                    {
                        "id": "other_company",
                        "name": "株式会社サンプル",
                        "aliases": ["サンプル会社"],
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        master_data,
        "EXTERNAL_COMPANIES_JSON_PATH",
        master_path,
    )
    master_data.get_external_companies.cache_clear()
    yield
    master_data.get_external_companies.cache_clear()


def test_match_external_company_by_official_name(external_company_master):
    result = master_data.match_external_company("有限会社ナカムラタイヤ")

    assert result["status"] == "matched"
    assert result["company"]["id"] == "nakamura_tire"


def test_match_external_company_by_alias(external_company_master):
    result = master_data.match_external_company("ナカムラタイヤ")

    assert result["status"] == "matched"
    assert result["company"]["id"] == "nakamura_tire"


def test_match_external_company_normalizes_width_and_spaces(
    external_company_master,
):
    result = master_data.match_external_company("（有） ナカムラタイヤ")

    assert result["status"] == "matched"
    assert result["company"]["id"] == "nakamura_tire"


def test_match_external_company_not_found(external_company_master):
    result = master_data.match_external_company("未登録会社")

    assert result == {"status": "not_found", "company": None}


def test_match_external_company_ambiguous(external_company_master):
    companies = list(master_data.get_external_companies())
    companies[1]["aliases"] = ("ナカムラタイヤ",)
    master_data.get_external_companies.cache_clear()

    # 同じ別名を持つ会社が2社ある状態を作る
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(
            master_data,
            "get_external_companies",
            lambda: tuple(companies),
        )
        result = master_data.match_external_company("ナカムラタイヤ")
    finally:
        monkeypatch.undo()

    assert result == {"status": "ambiguous", "company": None}


def test_match_external_company_unreadable(external_company_master):
    result = master_data.match_external_company("  ")

    assert result == {"status": "unreadable", "company": None}
