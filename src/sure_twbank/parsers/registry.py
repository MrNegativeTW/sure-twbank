from functools import partial

from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
import pdfplumber
from ..statements import StatementError
from .credit_card import cathay, fubon, mega, sinopac, taishin
from .credit_card.layout import parse_document

# 上傳頁依金融機構代碼順序顯示發卡銀行。
BANKS = {
    "fubon": "台北富邦",  # 012
    "cathay": "國泰世華",  # 013
    "mega": "兆豐銀行",  # 017
    "sinopac": "永豐銀行",  # 807
    "taishin": "台新銀行",  # 812
}
PARSERS = {
    ("credit_card", "sinopac"): partial(parse_document, layout=sinopac.LAYOUT),
    ("credit_card", "cathay"): partial(parse_document, layout=cathay.LAYOUT),
    ("credit_card", "fubon"): partial(parse_document, layout=fubon.LAYOUT),
    ("credit_card", "taishin"): taishin.parse_document,
    ("credit_card", "mega"): partial(parse_document, layout=mega.LAYOUT),
}


def parse(file, bank, password, statement_type="credit_card"):
    parser = PARSERS.get((statement_type, bank))
    if parser is None:
        raise StatementError("此銀行或文件類型尚未支援。")
    try:
        with pdfplumber.open(file, password=password or "") as pdf:
            if not 1 <= len(pdf.pages) <= 100:
                raise StatementError("請上傳 1 至 100 頁的帳單。")
            return parser(pdf)
    except PDFPasswordIncorrect as exc:
        raise StatementError(f"無法解鎖帳單，請檢查 CC_{bank.upper()}。") from exc
    except PDFSyntaxError as exc:
        raise StatementError("檔案不是可讀取的 PDF。") from exc
    except pdfplumber.utils.exceptions.PdfminerException as exc:
        if isinstance(exc.__cause__, PDFPasswordIncorrect) or isinstance(exc.__context__, PDFPasswordIncorrect):
            raise StatementError(f"無法解鎖帳單，請檢查 CC_{bank.upper()}。") from exc
        raise StatementError("無法讀取 PDF，請檢查檔案及文件密碼。") from exc
