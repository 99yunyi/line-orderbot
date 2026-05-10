import os
import json
from html import escape
from urllib.parse import parse_qs

from flask import Flask, request, abort, render_template_string
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration, ApiClient, MessagingApi,
    ReplyMessageRequest, PushMessageRequest, TextMessage,
)
from linebot.v3.webhooks import MessageEvent, PostbackEvent, TextMessageContent
from dotenv import load_dotenv

import db
import pay
import sheets
import flex_msgs

load_dotenv()
app = Flask(__name__)

_TOKEN  = os.environ['LINE_CHANNEL_ACCESS_TOKEN']
_SECRET = os.environ['LINE_CHANNEL_SECRET']
BASE_URL = os.environ['BASE_URL'].rstrip('/')

configuration = Configuration(access_token=_TOKEN)
handler = WebhookHandler(_SECRET)
db.init_db()


# ── LINE API helpers ───────────────────────────────────────────────────────────

def _api() -> MessagingApi:
    return MessagingApi(ApiClient(configuration))


def _reply(reply_token: str, messages):
    if not isinstance(messages, list):
        messages = [messages]
    with ApiClient(configuration) as client:
        MessagingApi(client).reply_message(
            ReplyMessageRequest(reply_token=reply_token, messages=messages)
        )


def _push(target: str, messages):
    if not isinstance(messages, list):
        messages = [messages]
    with ApiClient(configuration) as client:
        MessagingApi(client).push_message(
            PushMessageRequest(to=target, messages=messages)
        )


def _display_name(source_type: str, group_id: str | None, user_id: str) -> str:
    try:
        with ApiClient(configuration) as client:
            api = MessagingApi(client)
            if source_type == 'group' and group_id:
                return api.get_group_member_profile(group_id, user_id).display_name
            return api.get_profile(user_id).display_name
    except Exception:
        return '成員'


# ── Webhook entry ──────────────────────────────────────────────────────────────

@app.route('/webhook', methods=['POST'])
def webhook():
    sig  = request.headers.get('X-Line-Signature', '')
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, sig)
    except InvalidSignatureError:
        abort(400)
    return 'OK'


# ── Message handler ────────────────────────────────────────────────────────────

@handler.add(MessageEvent, message=TextMessageContent)
def on_message(event: MessageEvent):
    text        = event.message.text.strip()
    user_id     = event.source.user_id
    reply_token = event.reply_token
    src_type    = event.source.type

    if src_type == 'group':
        _group_msg(reply_token, text, event.source.group_id, user_id)
    else:
        _dm_msg(reply_token, text, user_id)


def _group_msg(reply_token: str, text: str, group_id: str, user_id: str):
    state_row = db.get_user_state(user_id)
    state     = state_row['state'] if state_row else 'idle'

    # Organizer is expected to send a Google Sheet URL
    if state == f'awaiting_sheet:{group_id}':
        if 'docs.google.com/spreadsheets' in text:
            menu = sheets.fetch_menu(text)
            if menu:
                sid = db.create_session(group_id, user_id, text, menu)
                db.set_user_state(user_id, 'idle')
                intro = TextMessage(
                    text=f"✅ 菜單已載入！共 {len(menu)} 個品項\n"
                         "請點選品項旁的「+ 加入」按鈕選購，完成後點「查看購物車」結帳 💳"
                )
                _reply(reply_token, [intro, flex_msgs.build_menu_carousel(menu, sid)])
            else:
                _reply(reply_token, TextMessage(
                    text="❌ 無法讀取菜單，請確認：\n"
                         "1. Google Sheet 已設為「知道連結的人可以檢視」\n"
                         "2. 格式：A欄=品名、B欄=價格、C欄=類別\n"
                         "3. 第一列為標題列"
                ))
        else:
            _reply(reply_token, TextMessage(text="請貼上 Google Sheet 連結 🔗"))
        return

    cmd = text.lower()

    if cmd in ('揪團', '!揪團', '/揪團'):
        if db.get_open_session(group_id):
            _reply(reply_token, TextMessage(
                text="⚠️ 已有進行中的揪團！\n輸入「結單」關閉，或「查看訂單」看統計"
            ))
            return
        db.set_user_state(user_id, f'awaiting_sheet:{group_id}')
        _reply(reply_token, TextMessage(
            text="📋 請貼上菜單的 Google Sheet 連結\n"
                 "（需設為「知道連結的人可以檢視」）\n\n"
                 "試算表格式：\n"
                 "  A欄：品名\n  B欄：價格（整數）\n  C欄：類別（選填）\n"
                 "  第一列為標題列（會自動跳過）"
        ))
        return

    if cmd in ('結單', '!結單', '/結單'):
        session = db.get_open_session(group_id)
        if not session:
            _reply(reply_token, TextMessage(text="目前沒有進行中的揪團"))
            return
        if session['organizer_id'] != user_id:
            _reply(reply_token, TextMessage(text="⚠️ 只有揪團發起人可以結單"))
            return
        db.close_session(session['id'])
        tally = db.get_session_tally(session['id'])
        if not tally['orders']:
            _reply(reply_token, TextMessage(text="🔒 揪團已結單，但沒有人完成付款"))
            return
        _reply(reply_token, [TextMessage(text="🔒 揪團已結單！"),
                              flex_msgs.build_tally(tally)])
        return

    if cmd in ('查看訂單', '!查看訂單', '/查看訂單'):
        session = db.get_open_session(group_id)
        if not session:
            _reply(reply_token, TextMessage(text="目前沒有進行中的揪團"))
            return
        tally = db.get_session_tally(session['id'])
        if not tally['orders']:
            _reply(reply_token, TextMessage(text="📭 目前還沒有人完成付款"))
            return
        _reply(reply_token, flex_msgs.build_tally(tally))
        return

    if cmd in ('菜單', '查看菜單'):
        session = db.get_open_session(group_id)
        if not session:
            _reply(reply_token, TextMessage(text="目前沒有進行中的揪團"))
            return
        menu = json.loads(session['menu_json'])
        _reply(reply_token, flex_msgs.build_menu_carousel(menu, session['id']))
        return

    if cmd in ('購物車', '我的購物車'):
        session = db.get_open_session(group_id)
        if not session:
            _reply(reply_token, TextMessage(text="目前沒有進行中的揪團"))
            return
        _show_cart(reply_token, user_id, session['id'])
        return

    if cmd in ('說明', 'help', '?', '？'):
        _reply(reply_token, TextMessage(
            text="🤖 揪團點餐 Bot 指令：\n\n"
                 "📌 揪團　　　　→ 開始新的揪團\n"
                 "📋 菜單　　　　→ 再次顯示菜單\n"
                 "🛒 購物車　　　→ 查看並結帳\n"
                 "📊 查看訂單　　→ 已付款統計\n"
                 "🔒 結單　　　　→ 關閉揪團（揪團者）"
        ))
        return


def _dm_msg(reply_token: str, text: str, user_id: str):
    _reply(reply_token, TextMessage(
        text="請在揪團群組中使用此 Bot 🤖\n\n"
             "可用指令：揪團 / 菜單 / 購物車 / 查看訂單 / 結單 / 說明"
    ))


def _show_cart(reply_token: str, user_id: str, session_id: int):
    cart = db.get_cart(user_id, session_id)
    if not cart:
        _reply(reply_token, TextMessage(
            text="🛒 您的購物車是空的\n點選菜單上的「+ 加入」按鈕選購品項"
        ))
        return
    _reply(reply_token, flex_msgs.build_cart(cart, session_id))


# ── Postback handler ───────────────────────────────────────────────────────────

@handler.add(PostbackEvent)
def on_postback(event: PostbackEvent):
    data        = parse_qs(event.postback.data)
    action      = data.get('action', [None])[0]
    user_id     = event.source.user_id
    reply_token = event.reply_token
    src_type    = event.source.type
    group_id    = getattr(event.source, 'group_id', None)

    if action == 'add_item':
        session_id = int(data['session'][0])
        idx        = int(data['idx'][0])

        session = db.get_session_by_id(session_id)
        if not session or session['status'] != 'collecting':
            _reply(reply_token, TextMessage(text="⚠️ 此揪團已結單，無法再加入品項"))
            return

        menu  = json.loads(session['menu_json'])
        item  = menu[idx]
        db.add_to_cart(user_id, session_id, item['name'], item['price'])

        cart  = db.get_cart(user_id, session_id)
        total = sum(i['unit_price'] * i['quantity'] for i in cart)
        lines = '\n'.join(f"  • {i['item_name']} ×{i['quantity']}" for i in cart)
        _reply(reply_token, TextMessage(
            text=f"✅ 已加入「{item['name']}」（${item['price']}）\n\n"
                 f"🛒 購物車：\n{lines}\n💰 小計：${total}\n\n"
                 "輸入「購物車」查看並結帳"
        ))
        return

    if action == 'checkout':
        session_id = int(data['session'][0])
        session    = db.get_session_by_id(session_id)

        if not session or session['status'] != 'collecting':
            _reply(reply_token, TextMessage(text="⚠️ 此揪團已結單"))
            return

        cart = db.get_cart(user_id, session_id)
        if not cart:
            _reply(reply_token, TextMessage(text="🛒 購物車是空的！請先選擇品項"))
            return

        total        = sum(i['unit_price'] * i['quantity'] for i in cart)
        display_name = _display_name(src_type, group_id, user_id)
        order_id     = db.create_pending_order(user_id, session_id, cart, total, display_name)

        result = pay.request_payment(
            order_id=str(order_id),
            amount=total,
            order_name='揪團訂餐',
            confirm_url=f'{BASE_URL}/pay/confirm',
            cancel_url=f'{BASE_URL}/pay/cancel',
        )

        if result and result.get('returnCode') == '0000':
            pay_url = result['info']['paymentUrl']['web']
            db.update_order_transaction(order_id, result['info']['transactionId'])
            lines = '\n'.join(
                f"  • {i['item_name']} ×{i['quantity']} = ${i['unit_price'] * i['quantity']}"
                for i in cart
            )
            _reply(reply_token, TextMessage(
                text=f"📋 訂單確認 — {display_name}\n{lines}\n"
                     f"💰 合計：${total}\n\n"
                     f"請點選連結完成 LINE Pay 付款：\n{pay_url}\n\n"
                     "⚠️ 付款完成後才會計入訂單！"
            ))
        else:
            err = (result or {}).get('returnMessage', '請稍後再試')
            db.get_order_by_id(order_id)    # keep the pending row for retry
            _reply(reply_token, TextMessage(
                text=f"❌ 建立付款連結失敗：{escape(err)}\n請輸入「購物車」重試"
            ))
        return

    if action == 'clear_cart':
        session_id = int(data['session'][0])
        db.clear_cart(user_id, session_id)
        _reply(reply_token, TextMessage(text="🗑 購物車已清空"))
        return


# ── LINE Pay callback routes ───────────────────────────────────────────────────

_SUCCESS_HTML = '''<!DOCTYPE html>
<html lang="zh-TW"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>付款成功</title>
<style>
  body{font-family:-apple-system,sans-serif;text-align:center;padding:60px 20px;background:#f0faf0}
  .icon{font-size:64px;margin-bottom:16px}
  h1{color:#06C755;font-size:24px;margin-bottom:8px}
  p{color:#555;font-size:16px}
</style></head>
<body>
  <div class="icon">✅</div>
  <h1>付款成功！</h1>
  <p>{{ msg }}</p>
  <p style="margin-top:32px;color:#aaa;font-size:14px">可以關閉此頁面並回到 LINE</p>
</body></html>'''

_FAIL_HTML = '''<!DOCTYPE html>
<html lang="zh-TW"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>付款失敗</title>
<style>
  body{font-family:-apple-system,sans-serif;text-align:center;padding:60px 20px;background:#fff0f0}
  .icon{font-size:64px;margin-bottom:16px}
  h1{color:#e53935;font-size:24px;margin-bottom:8px}
  p{color:#555;font-size:16px}
</style></head>
<body>
  <div class="icon">❌</div>
  <h1>{{ msg }}</h1>
  <p>請回到 LINE 重新嘗試</p>
</body></html>'''


@app.route('/pay/confirm')
def pay_confirm():
    transaction_id = request.args.get('transactionId')
    order_id_str   = request.args.get('orderId')

    if not transaction_id or not order_id_str:
        return render_template_string(_FAIL_HTML, msg='付款資訊不完整'), 400

    try:
        order = db.get_order_by_id(int(order_id_str))
    except ValueError:
        return render_template_string(_FAIL_HTML, msg='訂單不存在'), 404

    if not order:
        return render_template_string(_FAIL_HTML, msg='訂單不存在'), 404

    if order['status'] == 'paid':
        return render_template_string(_SUCCESS_HTML, msg='您已完成付款 🎉')

    result = pay.confirm_payment(transaction_id, order['total'])

    if result and result.get('returnCode') == '0000':
        db.mark_order_paid(order['id'])
        db.clear_cart(order['user_id'], order['session_id'])

        # Notify the group
        session = db.get_session_by_id(order['session_id'])
        if session:
            items     = json.loads(order['items_json'])
            items_str = '、'.join(f"{i['item_name']}×{i['quantity']}" for i in items)
            name      = order['display_name']
            _push(session['group_id'], TextMessage(
                text=f"✅ {name} 已付款完成！\n"
                     f"訂單：{items_str}\n"
                     f"金額：${order['total']}"
            ))

        return render_template_string(_SUCCESS_HTML, msg='您的訂單已確認！')

    err = escape((result or {}).get('returnMessage', '付款確認失敗'))
    return render_template_string(_FAIL_HTML, msg=err), 400


@app.route('/pay/cancel')
def pay_cancel():
    return render_template_string(_FAIL_HTML, msg='付款已取消')


@app.route('/')
def index():
    return '揪團點餐 Bot 運作中 🤖', 200


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
