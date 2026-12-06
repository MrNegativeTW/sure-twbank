from urllib.parse import quote

import httpx


class SureError(Exception):
    """可向使用者顯示的錯誤。"""


class ImportRejected(SureError):
    """Sure 明確拒絕建立匯入，可在修正後重試。"""


class SureClient:
    def __init__(self, settings, transport=None):
        if not settings.base_url or not settings.api_key:
            raise SureError("請先設定 SURE_BASE_URL 與 SURE_API_KEY。")
        self.client = httpx.Client(
            base_url=settings.base_url + "/api/v1/",
            headers={"X-Api-Key": settings.api_key},
            timeout=20, transport=transport, follow_redirects=False,
        )

    def close(self):
        self.client.close()

    def request(self, method, path, **kwargs):
        try:
            response = self.client.request(method, path, **kwargs)
        except httpx.RequestError as exc:
            raise SureError("無法取得 Sure 回應，請檢查服務連線。") from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise SureError(f"Sure 回傳無法辨識的資料（HTTP {response.status_code}）。") from exc
        if not isinstance(body, dict):
            raise SureError("Sure 回應格式不符。")
        if response.is_error or response.is_redirect:
            if path == "imports" and body.get("import_id"):
                return {"data": {"id": body["import_id"], "status": "pending"}}
            if (path == "imports" and response.status_code == 422
                    and body.get("error") in {"validation_failed", "invalid_file_type", "content_too_large", "file_too_large"}):
                raise ImportRejected("Sure 已拒絕建立匯入，請核對帳戶及欄位後再試。")
            raise SureError(f"Sure 回報 HTTP {response.status_code}，請核對設定及匯入紀錄。")
        return body

    def accounts(self):
        accounts = []
        page = 1
        while True:
            data = self.request("GET", "accounts", params={"page": page, "per_page": 100})
            if not isinstance(data.get("accounts"), list):
                raise SureError("Sure 帳戶清單格式不符。")
            accounts.extend(a for a in data["accounts"] if isinstance(a, dict)
                            and a.get("id") and a.get("account_type") == "credit_card"
                            and a.get("currency") == "TWD")
            pages = data.get("pagination", {}).get("total_pages")
            if not isinstance(pages, int) or pages < 0:
                raise SureError("Sure 分頁資訊不符。")
            if page >= pages:
                return accounts
            page += 1

    def preflight(self, payload, count):
        data = self.request("POST", "imports/preflight", json=payload).get("data", {})
        if (not data.get("valid") or data.get("errors") or data.get("warnings")
                or data.get("stats", {}).get("rows_count") != count):
            raise SureError("Sure 預檢未通過，請核對欄位、帳戶、筆數及匯入上限。")

    def publish(self, payload):
        # Sure 2026.11.30 checks for the string literal; newer releases accept it too.
        data = self.request("POST", "imports", json={**payload, "publish": "true"}).get("data", {})
        if not data.get("id"):
            raise SureError("Sure 回應缺少匯入識別碼。")
        return data

    def status(self, import_id):
        data = self.request("GET", "imports/" + quote(import_id, safe="")).get("data")
        if not isinstance(data, dict) or not isinstance(data.get("status"), str):
            raise SureError("Sure 匯入狀態格式不符。")
        return data["status"]
