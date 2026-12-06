import hashlib
import hmac
import io
import secrets
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .imports import import_payload
from .parsers.registry import BANKS, parse
from .settings import Settings
from .statements import StatementError
from .storage import Storage
from .sure_client import ImportRejected, SureClient, SureError

TEMPLATES = Jinja2Templates(directory=Path(__file__).with_name("templates"))
LIMIT = 25 * 1024 * 1024
COOKIE = "twbank_session"
STATUS_LABELS = {
    "draft": "待確認", "submitting": "送出中或結果待確認", "unknown": "送出結果待確認",
    "pending": "Sure 待處理", "importing": "Sure 處理中", "complete": "已完成",
    "failed": "匯入失敗", "reverting": "還原中", "revert_failed": "還原失敗",
    "reverted": "已還原", "cancelled": "已取消",
}


def create_app(settings=None, transport=None):
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(application):
        application.state.store = Storage(config.database)
        yield

    application = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    application.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")

    def owner(request):
        return request.cookies.get(COOKIE, "")

    def csrf_token(session):
        return hashlib.sha256(("twbank:" + session).encode()).hexdigest()

    def guard(request, csrf):
        session = owner(request)
        if not session or not hmac.compare_digest(csrf_token(session), csrf):
            raise HTTPException(403, "請重新開啟上傳頁面。")
        return session

    def render(request, template, *, session=None, **context):
        return TEMPLATES.TemplateResponse(request=request, name=template, context={
            "banks": BANKS, "csrf": csrf_token(session or owner(request)),
            "status_labels": STATUS_LABELS, **context,
        }, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def lookup(request, identifier):
        draft = application.state.store.get(owner(request), identifier)
        if not draft:
            raise HTTPException(404, "找不到這份預覽。")
        return draft

    def client():
        return SureClient(config, transport)

    def card_for(document):
        cards = {e["last4"] for e in document["entries"] if e["last4"]}
        return cards.pop() if len(cards) == 1 else ""

    def preview(request, draft, error="", selected=None, account=None):
        accounts = []
        try:
            with_api = client()
            try:
                accounts = with_api.accounts()
            finally:
                with_api.close()
            if not accounts:
                error = error or "Sure 找不到新臺幣信用卡帳戶。"
        except SureError as exc:
            error = error or str(exc)
        document = draft["document"]
        totals = {}
        for entry in document["entries"]:
            kind = entry["kind"]
            totals[kind] = totals.get(kind, Decimal(0)) + Decimal(entry["amount"])
        suggested = application.state.store.preference(owner(request), draft["bank"], card_for(document))
        return render(request, "preview.html", draft=draft, accounts=accounts, error=error,
                      suggested=account or suggested, selected=selected, totals=totals)

    @application.get("/")
    def home(request: Request):
        session = owner(request) or secrets.token_urlsafe(32)
        response = render(request, "upload.html", session=session)
        if not owner(request):
            response.set_cookie(COOKIE, session, httponly=True, samesite="strict",
                                secure=request.url.scheme == "https", max_age=90 * 86400)
        return response

    @application.post("/statements")
    def upload(request: Request, bank: str = Form(), csrf: str = Form(), file: UploadFile = None):
        session = guard(request, csrf)
        if file is None:
            return render(request, "upload.html", error="請選擇 PDF 檔案。")
        content = file.file.read(LIMIT + 1)
        if len(content) > LIMIT or b"%PDF-" not in content[:1024]:
            return render(request, "upload.html", error="請選擇 25 MiB 以下的 PDF 檔。")
        try:
            result = parse(io.BytesIO(content), bank, config.passwords.get(bank))
        except StatementError as exc:
            return render(request, "upload.html", error=str(exc))
        digest = hashlib.sha256(content).hexdigest()
        identifier = application.state.store.save(session, digest, bank, result)
        return RedirectResponse(f"/statements/{identifier}", status_code=303)

    @application.get("/statements/{identifier}")
    def show(request: Request, identifier: str):
        draft = lookup(request, identifier)
        if draft["status"] == "draft":
            return preview(request, draft)
        error = ""
        if draft["import_id"] and draft["status"] not in ("complete", "failed", "reverted", "revert_failed"):
            try:
                api = client()
                try:
                    status = api.status(draft["import_id"])
                finally:
                    api.close()
                if status in STATUS_LABELS:
                    application.state.store.record(owner(request), identifier, status)
                    draft["status"] = status
            except SureError as exc:
                error = str(exc)
        return render(request, "result.html", draft=draft, error=error)

    @application.post("/statements/{identifier}/confirm")
    def confirm(request: Request, identifier: str, account: str = Form(), csrf: str = Form(),
                selected: list[int] = Form(default=[]), reviewed: str = Form(default="")):
        session = guard(request, csrf)
        draft = lookup(request, identifier)
        back = RedirectResponse(f"/statements/{identifier}", status_code=303)
        if draft["status"] != "draft":
            return back
        doc = draft["document"]
        indexes = sorted(set(selected))
        def retry(message):
            return preview(request, draft, message, indexes, account)

        if not indexes or indexes[0] < 0 or indexes[-1] >= len(doc["entries"]):
            return retry("請選取有效的交易列。")
        if any(n["review"] for n in doc["notices"]) and reviewed != "yes":
            return retry("請核對有疑義的列與小計，再確認送出。")
        rows = [doc["entries"][i] for i in indexes]
        payload = import_payload(rows, account)
        try:
            api = client()
        except SureError as exc:
            return retry(str(exc))
        try:
            if account not in {a["id"] for a in api.accounts()}:
                return retry("請選擇有效的新臺幣信用卡帳戶。")
            api.preflight(payload, len(rows))
            store = application.state.store
            if not store.claim(session, identifier, account, indexes, draft["bank"], card_for(doc)):
                current = lookup(request, identifier)
                if current["status"] != "draft":
                    return back
                return retry("這份文件已送往相同帳戶，請查閱 Sure 匯入紀錄。")
            try:
                receipt = api.publish(payload)
            except ImportRejected as exc:
                store.record(session, identifier, "draft")
                return retry(str(exc))
            except SureError:
                store.record(session, identifier, "unknown")
                return back
            store.record(session, identifier, receipt.get("status") or "pending", receipt["id"])
            return back
        except SureError as exc:
            return retry(str(exc))
        finally:
            api.close()

    return application


app = create_app()
