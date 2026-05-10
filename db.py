import sqlite3
import json
import os
from contextlib import contextmanager

DB_PATH = os.environ.get('DB_PATH', 'orders.db')


@contextmanager
def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with _conn() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS sessions (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id      TEXT NOT NULL,
                organizer_id  TEXT NOT NULL,
                status        TEXT DEFAULT 'collecting',
                sheet_url     TEXT,
                menu_json     TEXT,
                created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS user_state (
                user_id    TEXT PRIMARY KEY,
                state      TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS cart_items (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  INTEGER NOT NULL,
                user_id     TEXT NOT NULL,
                item_name   TEXT NOT NULL,
                quantity    INTEGER DEFAULT 1,
                unit_price  INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id     INTEGER NOT NULL,
                user_id        TEXT NOT NULL,
                display_name   TEXT DEFAULT '成員',
                items_json     TEXT NOT NULL,
                total          INTEGER NOT NULL,
                transaction_id TEXT,
                status         TEXT DEFAULT 'pending',
                created_at     DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        ''')


# ── sessions ──────────────────────────────────────────────────────────────────

def create_session(group_id, organizer_id, sheet_url, menu):
    with _conn() as conn:
        cur = conn.execute(
            'INSERT INTO sessions (group_id, organizer_id, sheet_url, menu_json) VALUES (?,?,?,?)',
            (group_id, organizer_id, sheet_url, json.dumps(menu, ensure_ascii=False))
        )
        return cur.lastrowid


def get_open_session(group_id):
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE group_id=? AND status='collecting' ORDER BY id DESC LIMIT 1",
            (group_id,)
        ).fetchone()
        return dict(row) if row else None


def get_session_by_id(session_id):
    with _conn() as conn:
        row = conn.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
        return dict(row) if row else None


def close_session(session_id):
    with _conn() as conn:
        conn.execute("UPDATE sessions SET status='closed' WHERE id=?", (session_id,))


# ── user state ─────────────────────────────────────────────────────────────────

def get_user_state(user_id):
    with _conn() as conn:
        row = conn.execute('SELECT * FROM user_state WHERE user_id=?', (user_id,)).fetchone()
        return dict(row) if row else None


def set_user_state(user_id, state):
    with _conn() as conn:
        conn.execute(
            'INSERT OR REPLACE INTO user_state (user_id, state, updated_at) VALUES (?,?,CURRENT_TIMESTAMP)',
            (user_id, state)
        )


# ── cart ───────────────────────────────────────────────────────────────────────

def add_to_cart(user_id, session_id, item_name, price):
    with _conn() as conn:
        existing = conn.execute(
            'SELECT id FROM cart_items WHERE session_id=? AND user_id=? AND item_name=?',
            (session_id, user_id, item_name)
        ).fetchone()
        if existing:
            conn.execute('UPDATE cart_items SET quantity=quantity+1 WHERE id=?', (existing['id'],))
        else:
            conn.execute(
                'INSERT INTO cart_items (session_id, user_id, item_name, quantity, unit_price) VALUES (?,?,?,1,?)',
                (session_id, user_id, item_name, price)
            )


def get_cart(user_id, session_id):
    with _conn() as conn:
        rows = conn.execute(
            'SELECT * FROM cart_items WHERE session_id=? AND user_id=? ORDER BY id',
            (session_id, user_id)
        ).fetchall()
        return [dict(r) for r in rows]


def clear_cart(user_id, session_id):
    with _conn() as conn:
        conn.execute(
            'DELETE FROM cart_items WHERE session_id=? AND user_id=?',
            (session_id, user_id)
        )


# ── orders ─────────────────────────────────────────────────────────────────────

def create_pending_order(user_id, session_id, cart, total, display_name='成員'):
    with _conn() as conn:
        cur = conn.execute(
            'INSERT INTO orders (session_id, user_id, display_name, items_json, total) VALUES (?,?,?,?,?)',
            (session_id, user_id, display_name, json.dumps(cart, ensure_ascii=False), total)
        )
        return cur.lastrowid


def get_order_by_id(order_id):
    with _conn() as conn:
        row = conn.execute('SELECT * FROM orders WHERE id=?', (order_id,)).fetchone()
        return dict(row) if row else None


def update_order_transaction(order_id, transaction_id):
    with _conn() as conn:
        conn.execute(
            'UPDATE orders SET transaction_id=? WHERE id=?',
            (str(transaction_id), order_id)
        )


def mark_order_paid(order_id):
    with _conn() as conn:
        conn.execute("UPDATE orders SET status='paid' WHERE id=?", (order_id,))


def get_session_tally(session_id):
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE session_id=? AND status='paid' ORDER BY created_at",
            (session_id,)
        ).fetchall()

    orders = []
    item_totals: dict = {}
    grand_total = 0

    for row in rows:
        o = dict(row)
        o['items'] = json.loads(o['items_json'])
        orders.append(o)
        grand_total += o['total']
        for item in o['items']:
            key = item['item_name']
            if key not in item_totals:
                item_totals[key] = {'name': key, 'qty': 0, 'price': item['unit_price']}
            item_totals[key]['qty'] += item['quantity']

    return {
        'orders': orders,
        'item_totals': list(item_totals.values()),
        'grand_total': grand_total,
        'count': len(orders),
    }
