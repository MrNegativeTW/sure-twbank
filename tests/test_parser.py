from decimal import Decimal
from io import BytesIO

import pytest

from sure_twbank.parsers.credit_card import cathay, sinopac, taishin
from sure_twbank.parsers.credit_card.layout import parse_document
from sure_twbank.parsers.registry import parse
from sure_twbank.statements import StatementError, money, parse_date


class Page:
    width = 595
    page_number = 1

    def __init__(self, rows, cover="2026年1月 信用卡電子帳單"):
        self.rows = rows
        self.cover = cover

    def extract_text(self):
        return self.cover

    def extract_words(self, **kwargs):
        return [dict(x0=x, top=y * 11, text=t) for y, row in enumerate(self.rows) for x, t in row]


class Document:
    def __init__(self, *pages):
        self.pages = pages


def test_sinopac_year_rollover_and_subtotal_mismatch():
    pdf = Document(Page([
        [(42, "消費日"), (223, "帳單說明"), (333, "臺幣金額")],
        [(45, "12/31"), (84, "01/02"), (126, "1234"), (154, "商店"), (358, "1,020")],
        [(42, "無法辨識列"), (360, "200")],
        [(154, "您的正卡，本期應繳金額合計"), (360, "1,200")],
    ]))
    result = parse_document(pdf, sinopac.LAYOUT)
    row, = result.entries
    assert (row.date, row.booked, row.amount, row.last4) == ("2025-12-31", "2026-01-02", "-1020", "1234")
    assert sum(n.review for n in result.notices) == 2


def test_unknown_format_and_wrong_bank():
    with pytest.raises(StatementError):
        parse_document(Document(Page([])), cathay.LAYOUT)
    with pytest.raises(StatementError):
        parse(BytesIO(b"invalid"), "invalid", None)


def test_amount_and_date():
    assert money("-1,004.50") == Decimal("-1004.50")
    assert str(parse_date("115/11/02")) == "2026-11-02"
    for invalid in ("3,01", "10.2.3", "NaN"):
        with pytest.raises(ValueError):
            money(invalid)

def test_taishin_credit_with_wrapped_description_and_centered_dates():
    words = [
        {"x0": 160, "top": 30, "text": "信用卡消費折抵_測試"},
        {"x0": 75, "top": 35, "text": "115/09/01"},
        {"x0": 118, "top": 35, "text": "115/09/03"},
        {"x0": 329, "top": 35, "text": "-1,020"},
        {"x0": 160, "top": 40, "text": "股份有限公司"},
    ]
    entry = taishin.read_entry(words, page=2, last4="0123")
    assert entry.name == "信用卡消費折抵_測試股份有限公司"
    assert (entry.date, entry.booked) == ("2026-09-01", "2026-09-03")
    assert (entry.kind, entry.amount, entry.last4) == ("退款或折抵", "1020", "0123")
