"""LINE Pay v3 API client."""
import os
import hmac
import hashlib
import base64
import uuid
import json
import requests

CHANNEL_ID = os.environ.get('LINEPAY_CHANNEL_ID', '')
CHANNEL_SECRET = os.environ.get('LINEPAY_CHANNEL_SECRET', '')
SANDBOX = os.environ.get('LINEPAY_SANDBOX', 'true').lower() == 'true'

_BASE = 'https://sandbox-api-pay.line.me' if SANDBOX else 'https://api-pay.line.me'


def _sign(uri: str, body_str: str, nonce: str) -> str:
    message = CHANNEL_SECRET + uri + body_str + nonce
    digest = hmac.new(
        CHANNEL_SECRET.encode('utf-8'),
        message.encode('utf-8'),
        hashlib.sha256
    ).digest()
    return base64.b64encode(digest).decode('utf-8')


def _headers(uri: str, body_str: str) -> dict:
    nonce = str(uuid.uuid4())
    return {
        'Content-Type': 'application/json',
        'X-LINE-ChannelId': CHANNEL_ID,
        'X-LINE-Authorization-Nonce': nonce,
        'X-LINE-Authorization': _sign(uri, body_str, nonce),
    }


def request_payment(order_id: str, amount: int, order_name: str,
                    confirm_url: str, cancel_url: str) -> dict | None:
    uri = '/v3/payments/request'
    body = {
        'amount': amount,
        'currency': 'TWD',
        'orderId': order_id,
        'packages': [{
            'id': order_id,
            'amount': amount,
            'name': order_name,
            'products': [{'name': order_name, 'quantity': 1, 'price': amount}],
        }],
        'redirectUrls': {'confirmUrl': confirm_url, 'cancelUrl': cancel_url},
    }
    body_str = json.dumps(body, separators=(',', ':'))
    try:
        resp = requests.post(_BASE + uri, headers=_headers(uri, body_str),
                             data=body_str, timeout=10)
        return resp.json()
    except Exception as e:
        print(f'[LINE Pay] request error: {e}')
        return None


def confirm_payment(transaction_id: str, amount: int) -> dict | None:
    uri = f'/v3/payments/{transaction_id}/confirm'
    body = {'amount': amount, 'currency': 'TWD'}
    body_str = json.dumps(body, separators=(',', ':'))
    try:
        resp = requests.post(_BASE + uri, headers=_headers(uri, body_str),
                             data=body_str, timeout=10)
        return resp.json()
    except Exception as e:
        print(f'[LINE Pay] confirm error: {e}')
        return None
