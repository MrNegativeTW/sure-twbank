"""資料契約：解析器一律回傳帳戶收支方向的金額。"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
import re
import unicodedata


class StatementError(ValueError):
    pass


def normalized(text):
    return unicodedata.normalize("NFKC", text).strip()


def money(text):
    value = normalized(text)
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", value):
        raise ValueError("金額格式不符")
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("金額無法辨識") from exc


def parse_date(text, period=None):
    parts = normalized(text).split("/")
    if len(parts) == 3:
        y, m, d = map(int, parts)
        if len(parts[0]) == 3:
            y += 1911
        elif len(parts[0]) != 4:
            raise ValueError("年份不明")
    elif len(parts) == 2 and period:
        m, d = map(int, parts)
        year, month = period
        y = year - int(m > month)
    else:
        raise ValueError("日期格式不符")
    return date(y, m, d)


@dataclass
class Entry:
    date: str
    booked: str
    name: str
    amount: str
    kind: str
    page: int
    currency: str = "TWD"
    notes: str = ""
    last4: str = ""


@dataclass
class Notice:
    page: int
    message: str
    review: bool = False


@dataclass
class Statement:
    entries: list[Entry] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)
