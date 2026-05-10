"""Fetch menu from a public Google Sheet (CSV export)."""
import csv
import io
import re
import requests


def _sheet_info(url: str) -> tuple[str | None, str]:
    id_match = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
    gid_match = re.search(r'[#&?]gid=(\d+)', url)
    if not id_match:
        return None, '0'
    return id_match.group(1), (gid_match.group(1) if gid_match else '0')


def fetch_menu(sheet_url: str) -> list[dict] | None:
    """
    回傳 [{'name': str, 'price': int, 'category': str}, ...]
    Google Sheet 格式（第一列為標題列，之後每列）：
      A: 品名  B: 價格  C: 類別（選填）
    """
    sheet_id, gid = _sheet_info(sheet_url)
    if not sheet_id:
        return None

    export_url = (
        f'https://docs.google.com/spreadsheets/d/{sheet_id}'
        f'/export?format=csv&gid={gid}'
    )
    try:
        resp = requests.get(export_url, timeout=10)
        if resp.status_code != 200:
            return None

        reader = csv.reader(io.StringIO(resp.text))
        menu = []
        for i, row in enumerate(reader):
            if i == 0:          # 跳過標題列
                continue
            if len(row) < 2:
                continue
            try:
                name = row[0].strip()
                price = int(str(row[1]).strip().replace('$', '').replace(',', ''))
                category = row[2].strip() if len(row) > 2 and row[2].strip() else '其他'
                if name and price > 0:
                    menu.append({'name': name, 'price': price, 'category': category})
            except (ValueError, IndexError):
                continue

        return menu or None
    except Exception as e:
        print(f'[Sheets] fetch error: {e}')
        return None
