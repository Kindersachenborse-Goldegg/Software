import secrets
from datetime import datetime
from decimal import Decimal
from html import escape
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from barcode import EAN13
from barcode.writer import SVGWriter
from jinja2 import Environment, FileSystemLoader
from sqlalchemy import select
from sqlalchemy.orm import Session
from weasyprint import HTML

from app.db import LOCK_BARCODE, advisory_lock
from app.models import Item, List, Sale, Voucher

_TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=True,
)


def generate_ean13(db: Session) -> str:
    advisory_lock(db, LOCK_BARCODE)
    while True:
        # prefix 2 is in-store GS1 and never casts back to a shorter int
        body = "2" + "".join(str(secrets.randbelow(10)) for _ in range(11))
        code = EAN13(body).get_fullcode()
        item_exists = db.scalar(select(Item.id).where(Item.barcode == code))
        voucher_exists = db.scalar(select(Voucher.id).where(Voucher.code == code))
        if item_exists is None and voucher_exists is None:
            return code


def is_valid_ean13(code: str) -> bool:
    return (
        len(code) == 13 and code.isdigit() and EAN13(code[:12]).get_fullcode() == code
    )


def render_ean13_svg(code: str) -> str:
    if not is_valid_ean13(code):
        return f'<div class="barcode-text">{escape(code)}</div>'

    buffer = BytesIO()
    EAN13(code, writer=SVGWriter()).write(
        buffer,
        options={"write_text": True, "module_height": 10.0, "quiet_zone": 2.0},
    )
    svg = buffer.getvalue().decode("utf-8")
    # the xml declaration would sit in the middle of the html document
    if svg.startswith("<?xml"):
        svg = svg.split("?>", 1)[1].lstrip()
    return svg


def render_print_html(row: List) -> str:
    ordered = sorted(row.items, key=lambda entry: entry.id)
    items = [
        {
            "position": index,
            "name": item.name,
            "size": item.size or "",
            "price": item.price,
            "deleted": item.deleted,
            "barcode": item.barcode or "",
            "svg": "" if item.deleted else render_ean13_svg(item.barcode or ""),
        }
        for index, item in enumerate(ordered, start=1)
    ]
    return _TEMPLATES.get_template("print_list.html").render(
        list=row, seller=row.user, items=items
    )


def render_print_pdf(row: List) -> bytes:
    return HTML(string=render_print_html(row)).write_pdf()


def _format_timestamp(dt: datetime) -> str:
    try:
        local = dt.astimezone(ZoneInfo("Europe/Vienna"))
    except ZoneInfoNotFoundError:
        local = dt
    return local.strftime("%d.%m.%Y %H:%M")


def render_receipt_html(sale: Sale) -> str:
    ordered_items = sorted(sale.items, key=lambda line: line.id)
    ordered_vouchers = sorted(sale.vouchers, key=lambda voucher: voucher.id)
    items = [
        {
            "position": index,
            "name": line.item.name,
            "size": line.item.size or "",
            "price": line.price,
        }
        for index, line in enumerate(ordered_items, start=1)
    ]
    due = (sale.total - sale.discount).quantize(Decimal("0.01"))
    return _TEMPLATES.get_template("print_receipt.html").render(
        sale=sale,
        items=items,
        vouchers=ordered_vouchers,
        due=due,
        date=_format_timestamp(sale.created_at),
    )


def render_receipt_pdf(sale: Sale) -> bytes:
    return HTML(string=render_receipt_html(sale)).write_pdf()
