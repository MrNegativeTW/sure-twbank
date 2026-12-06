"""台新信用卡明細使用表格列界線對齊跨行摘要與置中的金額。"""
from decimal import Decimal
import re

from ...statements import Entry, Notice, Statement, StatementError, money, normalized, parse_date
from .layout import cell


HEADER = ("消費日", "入帳起息日", "消費明細", "新臺幣金額", "外幣金額")
CARD = re.compile(r"\(卡號末四碼\s*:\s*(\d{4})\)")
DATE = re.compile(r"(?:\d{3}|\d{4})/\d{1,2}/\d{1,2}")


def read_entry(words, page, last4):
    purchased = parse_date(cell(words, (74, 110.6)))
    booked = parse_date(cell(words, (110.6, 159.5)))
    description_words = [word for word in words if 159.5 <= word["x0"] < 298.9]
    # Words are already in reading order. Keep spaces within a printed line,
    # and rejoin the continuation of the merchant name on the next line.
    name = ""
    previous_top = None
    for word in description_words:
        if previous_top is not None and abs(word["top"] - previous_top) < 2:
            name += " "
        name += normalized(word["text"])
        previous_top = word["top"]
    if not name:
        raise ValueError("缺少消費明細")
    amount = money(cell(words, (298.9, 352.1))).copy_negate()
    kind = "消費" if amount < 0 else "退款或折抵"
    if re.search(r"自動扣繳|已繳款|信用卡繳款|自動轉帳繳款", name):
        kind = "繳款"
    foreign = cell(words, (472.9, 522))
    currency = cell(words, (446.3, 472.9))
    notes = f"原帳單外幣欄：{currency} {foreign}" if foreign else ""
    return Entry(purchased.isoformat(), booked.isoformat(), name, str(amount),
                 kind, page, notes=notes, last4=last4)


def parse_document(pdf):
    result = Statement()
    last4 = ""
    saw_header = False
    for page in pdf.pages:
        words = page.extract_words(x_tolerance=1, y_tolerance=2)
        date_words = [w for w in words if 74 <= w["x0"] < 110.6 and DATE.fullmatch(w["text"])]
        processed = set()
        for table in page.find_tables():
            # Ignore cover summaries, payment slips and unrelated page tables.
            left, _, right, _ = table.bbox
            if abs(left - 74) > 2 or abs(right - 522) > 2:
                continue
            inside = False
            for row in table.rows:
                _, top, _, bottom = row.bbox
                items = [w for w in words if left <= w["x0"] < right
                         and top <= (w["top"] + w["bottom"]) / 2 < bottom]
                raw = " ".join(normalized(w["text"]) for w in items)
                compact = raw.replace(" ", "")
                if all(label in compact for label in HEADER):
                    inside = saw_header = True
                    continue
                if not inside or not items:
                    continue
                processed.update(id(w) for w in items)
                card = CARD.search(raw)
                if card and not cell(items, (74, 159.5)):
                    last4 = card[1]
                    continue
                try:
                    result.entries.append(read_entry(items, page.page_number, last4))
                except ValueError:
                    result.notices.append(Notice(page.page_number, raw, True))
        if saw_header and any(id(w) not in processed for w in date_words):
            raise StatementError("台新帳單有明細位於已辨識表格之外，請核對版面。")
    if not saw_header or not result.entries:
        raise StatementError("找不到可匯入的台新信用卡明細，請核對文件類型及版面。")

    cover = normalized(pdf.pages[0].extract_text() or "")
    summary = re.search(r"^\s*\+?本期新增款項\s+([+-]?[\d,]+(?:\.\d+)?)\s*$", cover, re.MULTILINE)
    try:
        printed = money(summary[1]) if summary else None
    except ValueError:
        printed = None
    if printed is not None:
        net = -sum((Decimal(r.amount) for r in result.entries if r.kind != "繳款"), Decimal(0))
        message = f"本期新增款項 {printed:,.2f}，明細淨額 {net:,.2f}。"
        result.notices.append(Notice(1, message, printed != net))
    else:
        result.notices.append(Notice(1, "找不到本期新增款項，請核對明細合計。", True))
    return result
