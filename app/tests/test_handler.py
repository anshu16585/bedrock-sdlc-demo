import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "src"))
from handler import lambda_handler, quote


def test_discount():
    assert quote([{"qty": 2, "price_cents": 500}], "WELCOME10") == {
        "subtotal_cents": 1000, "total_cents": 900}


def test_spring15_discount():
    assert quote([{"qty": 2, "price_cents": 500}], "SPRING15") == {
        "subtotal_cents": 1000, "total_cents": 850}


def test_spring15_discount_edge_case():
    # Edge case: 15% off odd amounts should round down correctly
    # 333 * 15 // 100 = 49, so total = 333 - 49 = 284
    assert quote([{"qty": 1, "price_cents": 333}], "SPRING15") == {
        "subtotal_cents": 333, "total_cents": 284}


def test_unknown_code_is_ignored():
    assert quote([{"qty": 1, "price_cents": 999}], "NOPE")["total_cents"] == 999


def test_empty_order_rejected():
    with pytest.raises(ValueError):
        quote([])


def test_bad_request_returns_400():
    result = lambda_handler({"items": [{"qty": 0, "price_cents": 5}]}, None)
    assert result["statusCode"] == 400 and "error" in json.loads(result["body"])
