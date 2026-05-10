# LINE 揪團點餐 Bot

LINE 群組揪團訂飲料／便當機器人，支援 Google Sheet 菜單、購物車管理，以及 LINE Pay 付款驗證後才計入訂單。

---

## 專案結構

```
line-order-bot/
├── app.py          # Flask 主程式 + LINE webhook + LINE Pay 回呼
├── db.py           # SQLite 資料庫操作
├── pay.py          # LINE Pay v3 API 簽名與請求
├── sheets.py       # Google Sheet CSV 讀取
├── flex_msgs.py    # Flex Message 卡片建構
├── requirements.txt
├── render.yaml
└── .env.example
```

---

## 功能流程

```
揪團者 → 輸入「揪團」→ Bot 要求 Google Sheet 連結
      → 貼上連結 → Bot 顯示菜單 Flex 卡片

群組成員 → 點「+ 加入」→ Bot 回覆購物車內容
        → 輸入「購物車」→ 顯示購物車 + 結帳按鈕
        → 點「前往付款」→ Bot 傳送 LINE Pay 連結
        → 完成付款 → 伺服器確認 → 通知群組 ✅

揪團者 → 輸入「結單」→ Bot 顯示完整品項統計表
```

---

## 快速設定步驟

### 1. LINE Developers 設定

- 前往 [developers.line.biz](https://developers.line.biz/) 建立 Messaging API channel
- 取得 `Channel Access Token` 和 `Channel Secret`
- 啟用 **Allow bot to join group chats**

### 2. LINE Pay Sandbox

- 申請位置：[pay.line.me/developers](https://pay.line.me/developers/techsupport/sandbox/testflow.online)
- 取得 `Channel ID` 和 `Channel Secret Key`

### 3. Google Sheet 格式

將試算表設為「知道連結的人可以檢視」，第一列為標題列（會自動跳過），之後每列填入：

| A（品名） | B（價格） | C（類別） |
|---------|---------|---------|
| 雞腿便當 | 90 | 便當 |
| 排骨便當 | 80 | 便當 |
| 珍珠奶茶 | 55 | 飲料 |

### 4. 部署到 Render

1. 將專案推上 GitHub
2. 在 [render.com](https://render.com) 新增 Web Service，連結 GitHub repo
3. 至 **Environment** 頁面填入以下環境變數：

| 變數名稱 | 說明 |
|--------|------|
| `LINE_CHANNEL_ACCESS_TOKEN` | LINE Messaging API token |
| `LINE_CHANNEL_SECRET` | LINE Messaging API secret |
| `LINEPAY_CHANNEL_ID` | LINE Pay channel ID |
| `LINEPAY_CHANNEL_SECRET` | LINE Pay channel secret key |
| `BASE_URL` | `https://你的服務名稱.onrender.com`（無結尾斜線） |
| `LINEPAY_SANDBOX` | 測試期間填 `true`，正式上線改 `false` |

4. 部署完成後，將 Webhook URL 設到 LINE Developers：
   ```
   https://你的服務名稱.onrender.com/webhook
   ```

### 5. 本機測試（需 ngrok）

```bash
cd line-order-bot
pip install -r requirements.txt
cp .env.example .env     # 填入你的金鑰
python app.py
```

另開終端機啟動 ngrok：

```bash
ngrok http 5000
```

將 `https://xxxx.ngrok.io/webhook` 貼到 LINE Developers 的 Webhook URL。

---

## 群組指令一覽

| 指令 | 說明 | 誰可用 |
|-----|------|-------|
| `揪團` | 開始新的揪團，Bot 會要求菜單連結 | 任何人 |
| `菜單` | 再次顯示目前菜單卡片 | 任何人 |
| `購物車` | 查看自己的購物車並可結帳 | 任何人 |
| `查看訂單` | 顯示目前已付款的統計 | 任何人 |
| `結單` | 關閉揪團並顯示完整訂單統計 | 揪團發起人 |
| `說明` | 顯示指令清單 | 任何人 |

---

## 注意事項

- **資料持久性**：Render 免費版沒有持久磁碟，重啟後 SQLite 資料會清空。`render.yaml` 已將 `DB_PATH` 設為 `/tmp/orders.db`。正式使用建議串接 [Neon.tech](https://neon.tech) 免費 PostgreSQL。
- **LINE Pay 正式申請**：Sandbox 測試完畢後，需至 LINE Pay 商家後台申請正式帳號並將 `LINEPAY_SANDBOX` 改為 `false`。
- **每個群組同時只能有一個揪團**，結單後才能再次發起。
