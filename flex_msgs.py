"""Flex Message builders for LINE Bot."""
from linebot.v3.messaging import FlexMessage, FlexContainer

_GREEN = '#06C755'
_WHITE = '#FFFFFF'


def _flex(alt_text: str, contents: dict) -> FlexMessage:
    return FlexMessage(alt_text=alt_text,
                       contents=FlexContainer.from_dict(contents))


# ── Menu carousel ──────────────────────────────────────────────────────────────

def build_menu_carousel(menu: list[dict], session_id: int) -> FlexMessage:
    # Group by category
    categories: dict[str, list] = {}
    for idx, item in enumerate(menu):
        cat = item['category']
        if cat not in categories:
            categories[cat] = []
        categories[cat].append((idx, item))

    bubbles = [_category_bubble(cat, items, session_id)
               for cat, items in categories.items()]

    return _flex('📋 點餐菜單', {'type': 'carousel', 'contents': bubbles[:12]})


def _category_bubble(category: str, indexed_items: list, session_id: int) -> dict:
    rows = []
    for idx, item in indexed_items[:10]:
        rows.append({
            'type': 'box',
            'layout': 'horizontal',
            'paddingBottom': '10px',
            'contents': [
                {'type': 'text', 'text': item['name'], 'size': 'sm',
                 'color': '#333333', 'flex': 4, 'wrap': True},
                {'type': 'text', 'text': f"${item['price']}", 'size': 'sm',
                 'color': '#888888', 'flex': 2, 'align': 'end', 'gravity': 'center'},
                {
                    'type': 'button',
                    'flex': 2,
                    'height': 'sm',
                    'style': 'primary',
                    'color': _GREEN,
                    'action': {
                        'type': 'postback',
                        'label': '+ 加入',
                        'data': f'action=add_item&session={session_id}&idx={idx}',
                        'displayText': f'加入「{item["name"]}」',
                    },
                },
            ],
        })

    return {
        'type': 'bubble',
        'size': 'kilo',
        'header': {
            'type': 'box',
            'layout': 'vertical',
            'backgroundColor': _GREEN,
            'paddingAll': '12px',
            'contents': [
                {'type': 'text', 'text': f'🍽 {category}',
                 'color': _WHITE, 'weight': 'bold', 'size': 'md'},
            ],
        },
        'body': {
            'type': 'box',
            'layout': 'vertical',
            'paddingAll': '12px',
            'spacing': 'none',
            'contents': rows,
        },
        'footer': {
            'type': 'box',
            'layout': 'vertical',
            'contents': [{
                'type': 'button',
                'style': 'secondary',
                'height': 'sm',
                'action': {'type': 'message', 'label': '🛒 查看購物車', 'text': '購物車'},
            }],
        },
    }


# ── Cart summary ───────────────────────────────────────────────────────────────

def build_cart(cart: list[dict], session_id: int) -> FlexMessage:
    total = sum(i['unit_price'] * i['quantity'] for i in cart)

    rows = []
    for item in cart:
        sub = item['unit_price'] * item['quantity']
        rows.append({
            'type': 'box',
            'layout': 'horizontal',
            'paddingBottom': '6px',
            'contents': [
                {'type': 'text', 'text': item['item_name'], 'size': 'sm',
                 'flex': 4, 'wrap': True, 'color': '#333333'},
                {'type': 'text', 'text': f"×{item['quantity']}", 'size': 'sm',
                 'flex': 1, 'align': 'center', 'color': '#666666'},
                {'type': 'text', 'text': f"${sub}", 'size': 'sm',
                 'flex': 2, 'align': 'end', 'color': '#666666'},
            ],
        })

    contents = {
        'type': 'bubble',
        'header': {
            'type': 'box',
            'layout': 'vertical',
            'backgroundColor': _GREEN,
            'paddingAll': '12px',
            'contents': [
                {'type': 'text', 'text': '🛒 我的購物車',
                 'color': _WHITE, 'weight': 'bold', 'size': 'lg'},
            ],
        },
        'body': {
            'type': 'box',
            'layout': 'vertical',
            'paddingAll': '14px',
            'contents': [
                *rows,
                {'type': 'separator', 'margin': 'md'},
                {
                    'type': 'box',
                    'layout': 'horizontal',
                    'margin': 'md',
                    'contents': [
                        {'type': 'text', 'text': '合計', 'weight': 'bold',
                         'size': 'md', 'flex': 2},
                        {'type': 'text', 'text': f'${total}', 'weight': 'bold',
                         'size': 'lg', 'color': _GREEN, 'flex': 1, 'align': 'end'},
                    ],
                },
            ],
        },
        'footer': {
            'type': 'box',
            'layout': 'vertical',
            'spacing': 'sm',
            'contents': [
                {
                    'type': 'button',
                    'style': 'primary',
                    'color': _GREEN,
                    'action': {
                        'type': 'postback',
                        'label': '💳 前往付款',
                        'data': f'action=checkout&session={session_id}',
                        'displayText': '前往付款',
                    },
                },
                {
                    'type': 'button',
                    'style': 'secondary',
                    'action': {
                        'type': 'postback',
                        'label': '🗑 清空購物車',
                        'data': f'action=clear_cart&session={session_id}',
                        'displayText': '清空購物車',
                    },
                },
            ],
        },
    }

    return _flex('🛒 購物車', contents)


# ── Order tally ────────────────────────────────────────────────────────────────

def build_tally(tally: dict) -> FlexMessage:
    order_rows = []
    for o in tally['orders']:
        items_str = '、'.join(
            f"{i['item_name']}×{i['quantity']}" for i in o['items']
        )
        order_rows += [
            {
                'type': 'box',
                'layout': 'horizontal',
                'margin': 'sm',
                'contents': [
                    {'type': 'text', 'text': f"👤 {o['display_name']}",
                     'size': 'sm', 'weight': 'bold', 'flex': 3, 'color': '#333333'},
                    {'type': 'text', 'text': f"${o['total']}", 'size': 'sm',
                     'flex': 1, 'align': 'end', 'color': _GREEN},
                ],
            },
            {'type': 'text', 'text': items_str, 'size': 'xs',
             'color': '#888888', 'wrap': True, 'margin': 'xs'},
        ]

    summary_rows = [
        {
            'type': 'box',
            'layout': 'horizontal',
            'paddingBottom': '4px',
            'contents': [
                {'type': 'text', 'text': it['name'], 'size': 'sm',
                 'flex': 4, 'wrap': True},
                {'type': 'text', 'text': f"×{it['qty']}", 'size': 'sm',
                 'flex': 1, 'align': 'center', 'weight': 'bold', 'color': _GREEN},
                {'type': 'text', 'text': f"${it['price'] * it['qty']}", 'size': 'sm',
                 'flex': 2, 'align': 'end', 'color': '#666666'},
            ],
        }
        for it in tally['item_totals']
    ]

    def _section(title: str, rows: list) -> list:
        return [
            {'type': 'text', 'text': title, 'size': 'xs',
             'color': '#999999', 'weight': 'bold', 'margin': 'md'},
            {'type': 'separator', 'margin': 'xs'},
            *rows,
        ]

    contents = {
        'type': 'bubble',
        'size': 'mega',
        'header': {
            'type': 'box',
            'layout': 'vertical',
            'backgroundColor': _GREEN,
            'paddingAll': '16px',
            'contents': [
                {'type': 'text', 'text': '📊 訂單統計',
                 'color': _WHITE, 'weight': 'bold', 'size': 'xl'},
                {'type': 'text',
                 'text': f"共 {tally['count']} 筆已付款",
                 'color': '#CCFFCC', 'size': 'sm', 'margin': 'xs'},
            ],
        },
        'body': {
            'type': 'box',
            'layout': 'vertical',
            'paddingAll': '14px',
            'contents': [
                *_section('個人訂單', order_rows),
                *_section('品項統計', summary_rows),
                {'type': 'separator', 'margin': 'md'},
                {
                    'type': 'box',
                    'layout': 'horizontal',
                    'margin': 'md',
                    'contents': [
                        {'type': 'text', 'text': '💰 總金額',
                         'weight': 'bold', 'size': 'md', 'flex': 2},
                        {'type': 'text', 'text': f"${tally['grand_total']}",
                         'weight': 'bold', 'size': 'xl',
                         'color': _GREEN, 'flex': 1, 'align': 'end'},
                    ],
                },
            ],
        },
    }

    return _flex(
        f"📊 訂單統計：{tally['count']} 筆 / ${tally['grand_total']}",
        contents
    )
