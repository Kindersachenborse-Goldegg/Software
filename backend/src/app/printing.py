from html import escape
from io import BytesIO
from pathlib import Path

from barcode import EAN13
from barcode.writer import SVGWriter
from jinja2 import Environment, FileSystemLoader

from app.models import List

_TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=True,
)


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
