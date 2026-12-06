"""欄位界線採各銀行樣本的 PDF 點座標。欄位異常的列交由使用者核對。"""
from dataclasses import dataclass
from decimal import Decimal
import re

from ...statements import Entry, Notice, Statement, StatementError, money, normalized, parse_date


@dataclass(frozen=True)
class Layout:
    headers: tuple[str, ...]
    width: int
    purchase: tuple
    booked: tuple
    description: tuple
    amount: tuple
    end: str
    billing_month: str = ""
    card: tuple = ()
    foreign: tuple = ()
    foreign_currency: tuple = ()
    payment_in_description: bool = False
    optional_booked: bool = False
    skip: tuple = ()
    subtotal: str = ""
    opening: str = ""


def words_by_line(page):
    words = page.extract_words(x_tolerance=1, y_tolerance=2)
    lines = []
    for word in sorted(words, key=lambda w: w["top"]):
        if not lines or word["top"] - lines[-1][0]["top"] > 2:
            lines.append([])
        lines[-1].append(word)
    for line in lines:
        yield sorted(line, key=lambda w: w["x0"])


def cell(line, interval):
    if not interval:
        return ""
    left, right = interval
    return " ".join(normalized(w["text"]) for w in line if left <= w["x0"] < right)


def parse_document(pdf, layout):
    period = None
    if layout.billing_month:
        cover = normalized(pdf.pages[0].extract_text() or "")
        match = re.search(layout.billing_month, cover)
        if not match:
            raise StatementError("找不到帳單年月，無法判定交易年份。")
        y, m = map(int, match.groups())
        period = (y + 1911 if y < 1000 else y, m)

    result = Statement()
    opened = False
    saw_header = False
    section_total = Decimal(0)
    opening_balance = None

    def compare(label, expected, raw, page_number):
        match = re.search(r"([+-]?[\d,]+(?:\.\d+)?)$", raw)
        if not match:
            result.notices.append(Notice(page_number, f"{label}金額無法辨識。", True))
            return
        printed = money(match[1])
        if expected != printed:
            message = f"{label}列示 {printed:,.2f}，依交易列計算為 {expected:,.2f}。請核對原帳單。"
            result.notices.append(Notice(page_number, message, True))

    for page in pdf.pages:
        for line in words_by_line(page):
            raw = " ".join(normalized(w["text"]) for w in line)
            compact = raw.replace(" ", "")
            if all(label in compact for label in layout.headers):
                if abs(page.width - layout.width) > 2:
                    raise StatementError("明細表寬度與支援版面不符。")
                opened = saw_header = True
                continue
            if not opened:
                continue
            if layout.opening and re.search(layout.opening, compact):
                balance = re.search(r"([+-]?[\d,]+(?:\.\d+)?)$", raw)
                opening_balance = money(balance[1]) if balance else None
                result.notices.append(Notice(page.page_number, raw))
                continue
            if layout.subtotal and re.search(layout.subtotal, compact):
                compare("本期明細小計", section_total, raw, page.page_number)
                section_total = Decimal(0)
            if re.search(layout.end, compact):
                if opening_balance is not None:
                    net = sum(Decimal(row.amount) for row in result.entries)
                    compare("期末應繳金額", opening_balance - net, raw, page.page_number)
                result.notices.append(Notice(page.page_number, raw))
                opened = False
                continue
            buy = cell(line, layout.purchase)
            booked = cell(line, layout.booked)
            desc = cell(line, layout.description)
            amount = cell(line, layout.amount)
            if layout.payment_in_description:
                payment = re.fullmatch(r"(\d{3,4}/\d{1,2}/\d{1,2})\s*(已繳款金額.*)", desc)
                if payment:
                    buy, desc = payment.groups()
                    amount = cell(line, (472, 533))
            if compact.endswith("本期交易明細"):
                continue
            if not re.search(r"\d[/.-]\d", buy + " " + booked):
                if any(re.search(pattern, compact) for pattern in layout.skip):
                    if re.search(r"\d", raw):
                        result.notices.append(Notice(page.page_number, raw))
                else:
                    result.notices.append(Notice(page.page_number, raw, True))
                continue
            try:
                consumed = parse_date(buy, period)
                posted = parse_date(booked, period) if booked or not layout.optional_booked else None
                value = money(amount).copy_negate()
                if not desc:
                    raise ValueError("缺少交易摘要")
            except ValueError:
                result.notices.append(Notice(page.page_number, raw, True))
                continue
            kind = "消費" if value < 0 else "退款或折抵"
            if re.search(r"自動扣繳|已繳款|自動轉帳繳款|信用卡繳款", desc):
                kind = "繳款"
            if kind != "繳款":
                section_total -= value
            notes = ""
            fx = cell(line, layout.foreign)
            currency = cell(line, layout.foreign_currency)
            if fx:
                notes = f"原帳單外幣欄：{currency} {fx}".strip()
            card = cell(line, layout.card)
            result.entries.append(Entry(consumed.isoformat(), posted.isoformat() if posted else "",
                                        desc, str(value), kind, page.page_number, notes=notes,
                                        last4=card if re.fullmatch(r"\d{4}", card) else ""))
    if not saw_header:
        raise StatementError("找不到此銀行的信用卡明細表頭，請核對文件類型及銀行。")
    if opened:
        raise StatementError("找不到明細結束位置，請核對帳單版面。")
    if not result.entries:
        raise StatementError("找不到可確認的交易明細。")
    return result
