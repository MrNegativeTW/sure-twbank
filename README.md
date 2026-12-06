# Sure TWBank

將臺灣信用卡 PDF 對帳單匯入 Sure。支援永豐、國泰世華、台北富邦、兆豐與台新的樣本版面。後端在執行工具的主機上解密帳單。使用者核對明細並確認後，系統才傳送交易到 Sure。

## 在 Mac 開發

安裝 Python 3.13 及 uv，在專案根目錄執行：

```sh
uv sync --locked
uv run uvicorn sure_twbank.app:app --reload --host 127.0.0.1 --port 3010
```

已建立虛擬環境時，也可以直接執行 `.venv/bin/python -m uvicorn sure_twbank.app:app --host 127.0.0.1 --port 3010`。瀏覽 `http://127.0.0.1:3010`。首次設定可從 `.env.example` 建立 `.env`，填寫五家銀行各自的 `CC_*` 密碼。應用程式啟動時讀取設定。只做解析與預覽時，Sure 連線資訊可以留空。帳戶對帳單的 `CHECKING_*` 保留給後續階段。

若要匯入，設定 `SURE_BASE_URL` 為 Sure 的服務根網址，`SURE_API_KEY` 需可讀取帳戶及建立交易匯入。選擇新臺幣信用卡帳戶，核對交易列、來源頁碼及小計差異，按「確認送到 Sure」。匯入日期優先採入帳日，繳款列預設不勾選。送出結果未知時請先查閱 Sure 匯入紀錄。

SQLite 預設使用 `data/twbank.sqlite3`，可用 `TWBANK_DB` 指定位置。同一瀏覽器可重新上傳相同檔案以開啟該次預覽或結果。

## 測試

```sh
uv run pytest
```

一般測試使用合成資料與模擬 Sure 回應。私人樣本測試另外讀取 `test_data/<銀行>/` 與 `.env` 的對應密碼，缺少檔案或密碼時會略過。六份實際 PDF 中有五份信用卡帳單，永豐電子綜合對帳單屬於後續階段。

## 部署至 Ubuntu Docker Engine

在 Ubuntu 的 `.env` 設定 `PROXY_NETWORK_NAME`、`SURE_BASE_URL`、`SURE_API_KEY` 與信用卡 PDF 密碼。Compose 將設定檔唯讀掛載為服務 secret，請確認容器的 app 使用者可讀取該檔。將 `SURE_BASE_URL` 設為該網路上 Sure Web 服務的實際內部根網址。

```sh
docker compose up -d --build
```

持久化資料存於 `twbank-data` volume。設定既有代理服務將**限授權使用者存取**的入口指向 `twbank:3010`；此工具共用部署者的 Sure API 金鑰，瀏覽器工作階段用於區分預覽。Compose 預設僅讓 proxy network 存取服務。
