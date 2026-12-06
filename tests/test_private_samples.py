"""僅在開發者提供本機信用卡樣本與密碼時執行。"""
from pathlib import Path
import os

from dotenv import dotenv_values
import pytest

from sure_twbank.parsers.registry import parse
from sure_twbank.statements import StatementError

ROOT = Path(os.environ.get("TWBANK_SAMPLE_ROOT", Path(__file__).resolve().parents[1]))


@pytest.mark.parametrize(("bank", "filename", "count", "payments", "has_difference"), [
    ("sinopac", "永豐銀行信用卡帳單.pdf", 3, 0, True),
    ("cathay", "信用卡電子帳單消費明細_11511.pdf", 39, 1, False),
    ("fubon", "115年11月.pdf", 2, 1, False),
    ("taishin", "TSB_Creditcard_Estatement_202609.pdf", 4, 0, False),
    ("mega", "MEGA_ebill_11511.pdf", 19, 1, False),
])
def test_sample(bank, filename, count, payments, has_difference):
    key = "CC_" + bank.upper()
    path = ROOT / "test_data" / bank / filename
    password = os.getenv(key) or dotenv_values(ROOT / ".env", interpolate=False).get(key)
    if not path.exists() or not password:
        pytest.skip("本機未提供指定的測試樣本或密碼")
    with path.open("rb") as stream:
        result = parse(stream, bank, password)
    assert len(result.entries) == count
    assert sum(e.kind == "繳款" for e in result.entries) == payments
    assert any(n.review for n in result.notices) == has_difference
    with path.open("rb") as stream, pytest.raises(StatementError):
        parse(stream, bank, "incorrect-test-password")
