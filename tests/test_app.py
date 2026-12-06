import csv
from io import StringIO
import json
from pathlib import Path
import re
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from sure_twbank.app import create_app
from sure_twbank.statements import Entry, Statement


class FakeSure:
    def __init__(self):
        self.calls = []
        self.bad_preflight = False
        self.timeout = False
        self.rejected = False

    def __call__(self, request):
        self.calls.append(request)
        assert request.headers["X-Api-Key"] == "test-key"
        path = request.url.path
        if path == "/api/v1/accounts":
            return httpx.Response(200, json={
                "accounts": [{"id": "card", "name": "測試卡", "account_type": "credit_card", "currency": "TWD"}],
                "pagination": {"total_pages": 1},
            })
        if path == "/api/v1/imports/preflight":
            return httpx.Response(200, json={"data": {"valid": not self.bad_preflight,
                                  "errors": [], "warnings": [], "stats": {"rows_count": 1}}})
        if path == "/api/v1/imports":
            if json.loads(request.content).get("publish") != "true":
                return httpx.Response(201, json={"data": {"id": "draft", "status": "pending"}})
            if self.rejected:
                return httpx.Response(422, json={"error": "validation_failed"})
            if self.timeout:
                raise httpx.ReadTimeout("simulated", request=request)
            return httpx.Response(201, json={"data": {"id": "import-1", "status": "importing"}})
        if path == "/api/v1/imports/import-1":
            return httpx.Response(200, json={"data": {"id": "import-1", "status": "complete"}})
        raise AssertionError(path)

    @property
    def writes(self):
        return [r for r in self.calls if r.url.path == "/api/v1/imports"]


def token(response):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', response.text)[1]


@pytest.fixture()
def setup(tmp_path, monkeypatch):
    fake = FakeSure()
    config = SimpleNamespace(database=tmp_path / "db.sqlite", passwords={"sinopac": "test"},
                             base_url="http://sure.test", api_key="test-key")
    result = Statement([
        Entry("2026-04-11", "2026-04-12", '測試, "商店"', "-120", "消費", 1),
        Entry("2026-04-15", "", "繳款", "120", "繳款", 1),
    ])
    monkeypatch.setattr("sure_twbank.app.parse", lambda file, bank, password: result)
    app = create_app(config, httpx.MockTransport(fake))
    with TestClient(app) as browser:
        csrf = token(browser.get("/"))
        receipt = browser.post("/statements", data={"bank": "sinopac", "csrf": csrf},
                               files={"file": ("statement.pdf", b"%PDF-1.4\nsynthetic")},
                               follow_redirects=False)
        assert receipt.status_code == 303
        path = receipt.headers["location"]
        yield browser, csrf, path, fake


def confirmation(csrf):
    return {"csrf": csrf, "account": "card", "selected": "0"}


def test_confirm_once_and_poll(setup):
    browser, csrf, path, fake = setup
    response = browser.get(path)
    assert response.status_code == 200 and "測試卡" in response.text
    assert not fake.writes
    assert re.search(r'value="1"\s*>', response.text)  # 繳款預設不勾選
    assert browser.post(path + "/confirm", data=confirmation(csrf)).status_code == 200
    sent, = fake.writes
    payload = json.loads(sent.content)
    preflight = next(r for r in fake.calls if r.url.path.endswith("/preflight"))
    assert {**json.loads(preflight.content), "publish": "true"} == payload
    assert list(csv.DictReader(StringIO(payload["raw_file_content"]))) == [
        {"date": "2026-04-12", "name": '測試, "商店"', "amount": "-120", "currency": "TWD", "notes": ""}
    ]
    assert "已完成" in browser.get(path).text
    browser.post(path + "/confirm", data=confirmation(csrf))
    assert len(fake.writes) == 1


def test_preflight_reject_and_timeout(setup):
    browser, csrf, path, fake = setup
    fake.bad_preflight = True
    response = browser.post(path + "/confirm", data=confirmation(csrf))
    assert "預檢未通過" in response.text and not fake.writes
    fake.bad_preflight = False
    fake.timeout = True
    response = browser.post(path + "/confirm", data=confirmation(csrf))
    assert "送出結果待確認" in response.text
    browser.post(path + "/confirm", data=confirmation(csrf))
    assert len(fake.writes) == 1


def test_session_and_invalid_account(setup):
    browser, csrf, path, fake = setup
    assert browser.post(path + "/confirm", data=confirmation("wrong")).status_code == 403
    browser.post(path + "/confirm", data={**confirmation(csrf), "account": "other"})
    assert not fake.writes
    browser.cookies.clear()
    assert browser.get(path).status_code == 404


def test_real_pdf_upload_and_confirmation(tmp_path):
    from dotenv import dotenv_values
    import os

    sample_root = Path(os.environ.get("TWBANK_SAMPLE_ROOT", Path(__file__).resolve().parents[1]))
    pdf = sample_root / "test_data/sinopac/永豐銀行信用卡帳單.pdf"
    password = dotenv_values(sample_root / ".env", interpolate=False).get("CC_SINOPAC")
    if not pdf.exists() or not password:
        pytest.skip("本機未提供永豐樣本或密碼")
    fake = FakeSure()
    cfg = SimpleNamespace(database=tmp_path / "review.sqlite3", passwords={"sinopac": password},
                          base_url="http://sure.test", api_key="test-key")
    with TestClient(create_app(cfg, httpx.MockTransport(fake))) as browser:
        csrf = token(browser.get("/"))
        with pdf.open("rb") as stream:
            page = browser.post("/statements", data={"bank":"sinopac", "csrf": csrf},
                                files={"file": ("statement.pdf", stream, "application/pdf")})
        assert page.status_code == 200
        assert page.text.count('name="selected"') == 3
        assert 'name="reviewed"' in page.text
        path = page.url.path + "/confirm"
        blocked = browser.post(path, data=confirmation(csrf))
        assert "請核對有疑義" in blocked.text and not fake.writes
        done = browser.post(path, data={**confirmation(csrf), "reviewed":"yes"})
        assert "已完成" in done.text and len(fake.writes) == 1


def test_explicit_rejection_can_be_corrected(setup):
    browser, csrf, path, fake = setup
    fake.rejected = True
    response = browser.post(path + "/confirm", data=confirmation(csrf))
    assert "已拒絕建立匯入" in response.text
    fake.rejected = False
    response = browser.post(path + "/confirm", data=confirmation(csrf))
    assert "已完成" in response.text
