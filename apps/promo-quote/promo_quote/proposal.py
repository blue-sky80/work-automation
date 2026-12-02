"""제안서 PPTX 생성 (python-pptx).

표지 → 제안 요약 → 추천 제품 비교표 → 제품별 상세(또는 견적 요약) → 진행 일정 → 마무리
구성의 16:9 제안서를 만듭니다.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import Any, Iterable, Sequence

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

SLIDE_WIDTH = Inches(13.333)
SLIDE_HEIGHT = Inches(7.5)

NAVY = RGBColor(0x14, 0x2A, 0x54)
BLUE = RGBColor(0x2F, 0x6B, 0xE0)
INK = RGBColor(0x1B, 0x24, 0x33)
MUTED = RGBColor(0x6B, 0x76, 0x88)
LIGHT = RGBColor(0xF3, 0xF6, 0xFC)
LINE = RGBColor(0xDD, 0xE3, 0xEF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "맑은 고딕"

MARGIN = Inches(0.8)
CONTENT_WIDTH = SLIDE_WIDTH - MARGIN * 2


def _set_font(run, size: float, bold: bool = False, color: RGBColor = INK, name: str = FONT) -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run.font.name = name
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        ea = rpr.makeelement(qn("a:ea"), {})
        rpr.append(ea)
    ea.set("typeface", name)


def _text(
    slide,
    left: Emu,
    top: Emu,
    width: Emu,
    height: Emu,
    text: Any,
    *,
    size: float = 16,
    bold: bool = False,
    color: RGBColor = INK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.2,
):
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    lines = str(text if text is not None else "").split("\n")
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.line_spacing = line_spacing
        run = paragraph.add_run()
        run.text = line
        _set_font(run, size, bold, color)
    return box


def _rect(slide, left, top, width, height, fill: RGBColor, line: RGBColor | None = None):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(0.75)
    shape.shadow.inherit = False
    return shape


def _blank_slide(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def _won(value: Any) -> str:
    try:
        return f"{int(value):,}원"
    except (TypeError, ValueError):
        return "-"


def _header(slide, title: str, subtitle: str = "") -> None:
    _rect(slide, 0, 0, SLIDE_WIDTH, Inches(0.12), NAVY)
    _text(slide, MARGIN, Inches(0.5), CONTENT_WIDTH, Inches(0.55), title, size=27, bold=True, color=NAVY)
    if subtitle:
        _text(slide, MARGIN, Inches(1.08), CONTENT_WIDTH, Inches(0.35), subtitle, size=13, color=MUTED)
    _rect(slide, MARGIN, Inches(1.5), CONTENT_WIDTH, Emu(9525), LINE)


def _footer(slide, supplier_name: str, page: str = "") -> None:
    label = supplier_name or "판촉물 제안서"
    _text(
        slide,
        MARGIN,
        SLIDE_HEIGHT - Inches(0.55),
        CONTENT_WIDTH,
        Inches(0.3),
        f"{label}   |   {page}".strip(" |"),
        size=9,
        color=MUTED,
    )


def _table(
    slide,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    left=MARGIN,
    top=Inches(1.75),
    width=CONTENT_WIDTH,
    widths: Sequence[float] | None = None,
    font_size: float = 11,
    row_height: float = 0.42,
    header_fill: RGBColor = NAVY,
):
    row_count = len(rows) + 1
    shape = slide.shapes.add_table(row_count, len(headers), left, top, width, Inches(row_height * row_count))
    table = shape.table
    if widths:
        total_inches = int(width) / 914400
        factor = total_inches / sum(widths)
        for index, part in enumerate(widths):
            table.columns[index].width = Inches(part * factor)
    for index, header in enumerate(headers):
        cell = table.cell(0, index)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_fill
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.1)
        cell.margin_right = Inches(0.06)
        cell.margin_top = Inches(0.03)
        cell.margin_bottom = Inches(0.03)
        cell.text = str(header)
        for paragraph in cell.text_frame.paragraphs:
            paragraph.alignment = PP_ALIGN.CENTER
            for run in paragraph.runs:
                _set_font(run, font_size, True, WHITE)
    for row_index, row in enumerate(rows, start=1):
        table.rows[row_index].height = Inches(row_height)
        for column_index, value in enumerate(row):
            cell = table.cell(row_index, column_index)
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE if row_index % 2 else LIGHT
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.1)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            cell.text = "" if value is None else str(value)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT if column_index == 1 else PP_ALIGN.CENTER
                for run in paragraph.runs:
                    _set_font(run, font_size, False, INK)
    return table


def _chunks(values: Sequence[Any], size: int) -> list[list[Any]]:
    return [list(values[index:index + size]) for index in range(0, len(values), size)] or [[]]


def _date_text(value: str | None) -> str:
    text = (value or "").strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        return text or date.today().strftime("%Y년 %m월 %d일")
    return f"{parsed.year}년 {parsed.month}월 {parsed.day}일"


def _cover(prs, *, title: str, client: dict, supplier: dict, date_text: str, product_count: int):
    slide = _blank_slide(prs)
    _rect(slide, 0, 0, SLIDE_WIDTH, SLIDE_HEIGHT, NAVY)
    _rect(slide, 0, 0, Inches(0.28), SLIDE_HEIGHT, BLUE)

    _text(slide, MARGIN, Inches(1.35), Inches(6), Inches(0.4), "PROPOSAL  ·  판촉물 제안", size=13, bold=True, color=RGBColor(0x9D, 0xB8, 0xF0))
    title_size = 40 if len(title) <= 24 else (34 if len(title) <= 38 else 28)
    _text(slide, MARGIN, Inches(1.95), Inches(11.2), Inches(1.9), title, size=title_size, bold=True, color=WHITE, line_spacing=1.12)
    _rect(slide, MARGIN, Inches(4.05), Inches(1.1), Inches(0.06), BLUE)

    receiver = client.get("name") or "고객사"
    _text(slide, MARGIN, Inches(4.45), Inches(9), Inches(0.5), f"{receiver} 귀하", size=22, color=RGBColor(0xDC, 0xE5, 0xF7))
    if product_count:
        _text(slide, MARGIN, Inches(5.02), Inches(9), Inches(0.4), f"추천 품목 {product_count}종", size=14, color=RGBColor(0x9D, 0xB8, 0xF0))

    _text(slide, MARGIN, Inches(6.45), Inches(6), Inches(0.35), date_text, size=13, color=RGBColor(0xC7, 0xD5, 0xEE))
    supplier_line = "  |  ".join(
        part for part in (supplier.get("supplier_name"), supplier.get("supplier_phone")) if part
    )
    _text(slide, MARGIN, Inches(6.8), Inches(9), Inches(0.35), supplier_line or "판촉물 전문 공급사", size=13, color=WHITE)
    return slide


def _summary(prs, *, title: str, client: dict, supplier: dict, purpose: str, products: Sequence[dict], quote: dict | None, date_text: str, page: str):
    slide = _blank_slide(prs)
    _header(slide, "제안 요약", f"{client.get('name', '')} 맞춤 판촉물 제안")
    _footer(slide, supplier.get("supplier_name", ""), page)

    _text(slide, MARGIN, Inches(1.85), Inches(6.2), Inches(0.4), "제안 목적", size=15, bold=True, color=BLUE)
    body = purpose or (
        f"{client.get('name', '고객사')}의 판촉·기념 행사에 맞추어 실용성과 브랜드 노출을 함께 고려한 "
        "판촉물을 제안드립니다. 수량과 예산에 맞춘 최적 구성을 함께 조정해 드리겠습니다."
    )
    _text(slide, MARGIN, Inches(2.3), Inches(6.2), Inches(3.4), body, size=13, color=INK, line_spacing=1.5)

    card_left = Inches(7.4)
    card_width = SLIDE_WIDTH - card_left - MARGIN
    _rect(slide, card_left, Inches(1.85), card_width, Inches(4.6), LIGHT, LINE)
    _text(slide, card_left + Inches(0.35), Inches(2.1), card_width - Inches(0.7), Inches(0.4), "추천 포인트", size=15, bold=True, color=NAVY)

    points: list[str] = []
    if products:
        names = ", ".join(product.get("name", "") for product in products[:3])
        if len(products) > 3:
            names += f" 외 {len(products) - 3}종"
        points.append(f"추천 품목 {len(products)}종 · {names}")
        categories = list(dict.fromkeys(product.get("category", "") for product in products if product.get("category")))
        if categories:
            points.append("카테고리: " + ", ".join(categories[:4]))
        lead_values = [int(product.get("lead_days") or 0) for product in products if product.get("lead_days")]
        if lead_values:
            points.append(f"예상 제작 기간: 최소 {min(lead_values)}일 ~ 최대 {max(lead_values)}일")
        moqs = [int(product.get("moq") or 0) for product in products if product.get("moq")]
        if moqs:
            points.append(f"최소 주문 수량(MOQ): {min(moqs):,}개부터")
    if quote:
        points.append(f"견적 금액: {_won(quote.get('grand_total'))} (부가세 포함)")
        points.append(f"견적 품목 {len(quote.get('items') or [])}건 · 견적번호 {quote.get('quote_no', '')}")
    points.append("시안 확인 후 제작 착수 · 납기 일정 협의 가능")

    top = Inches(2.65)
    for point in points[:5]:
        _rect(slide, card_left + Inches(0.35), top + Inches(0.09), Inches(0.09), Inches(0.09), BLUE)
        _text(slide, card_left + Inches(0.62), top, card_width - Inches(1.0), Inches(0.55), point, size=12.5, color=INK)
        top += Inches(0.62)
    return slide


def _product_table_slides(prs, *, products: Sequence[dict], supplier: dict, page_start: int) -> int:
    headers = ["No", "품명", "규격", "MOQ", "인쇄 방식", "단가", "제작기간"]
    widths = [0.5, 2.5, 2.4, 1.0, 2.2, 1.6, 1.2]
    pages = _chunks(products, 8)
    page = page_start
    for index, chunk in enumerate(pages, start=1):
        slide = _blank_slide(prs)
        suffix = f" ({index}/{len(pages)})" if len(pages) > 1 else ""
        _header(slide, f"추천 제품 비교{suffix}", "수량·인쇄 방식에 따라 단가가 조정될 수 있습니다.")
        _footer(slide, supplier.get("supplier_name", ""), str(page))
        page += 1
        rows = []
        for order, product in enumerate(chunk, start=1 + (index - 1) * 8):
            rows.append(
                [
                    order,
                    product.get("name", ""),
                    product.get("spec", "") or "-",
                    f"{int(product.get('moq') or 0):,}",
                    ", ".join(product.get("print_methods") or []) or "협의",
                    _won(product.get("base_price")),
                    f"{int(product.get('lead_days') or 0)}일",
                ]
            )
        _table(slide, headers, rows, widths=widths, top=Inches(1.78), font_size=11, row_height=0.44)
        _text(
            slide,
            MARGIN,
            Inches(6.5),
            CONTENT_WIDTH,
            Inches(0.4),
            "* 표기 단가는 기준 단가이며, 최종 견적은 수량·인쇄 사양 확정 후 안내드립니다.",
            size=10,
            color=MUTED,
        )
    return page


def _product_detail_slides(prs, *, products: Sequence[dict], supplier: dict, page_start: int) -> int:
    page = page_start
    for product in products[:8]:
        slide = _blank_slide(prs)
        _header(slide, product.get("name", "제품"), product.get("category", ""))
        _footer(slide, supplier.get("supplier_name", ""), str(page))
        page += 1

        rows = [
            ("규격 / 소재", product.get("spec", "") or "-"),
            ("색상 옵션", product.get("colors", "") or "-"),
            ("최소 주문 수량", f"{int(product.get('moq') or 0):,}개"),
            ("지원 인쇄 방식", ", ".join(product.get("print_methods") or []) or "협의"),
            ("기본 인쇄판비", _won(product.get("plate_cost"))),
            ("예상 제작 기간", f"{int(product.get('lead_days') or 0)}일"),
        ]
        top = Inches(2.0)
        for label, value in rows:
            _text(slide, MARGIN, top, Inches(2.6), Inches(0.4), label, size=12, color=MUTED)
            _text(slide, Inches(3.5), top, Inches(4.6), Inches(0.4), value, size=13, bold=True, color=INK)
            _rect(slide, MARGIN, top + Inches(0.46), Inches(7.6), Emu(6350), LINE)
            top += Inches(0.62)

        card_left = Inches(8.6)
        card_width = SLIDE_WIDTH - card_left - MARGIN
        _rect(slide, card_left, Inches(2.0), card_width, Inches(2.5), NAVY)
        _text(slide, card_left + Inches(0.3), Inches(2.25), card_width - Inches(0.6), Inches(0.35), "기준 단가", size=12, color=RGBColor(0x9D, 0xB8, 0xF0))
        _text(slide, card_left + Inches(0.3), Inches(2.65), card_width - Inches(0.6), Inches(0.7), _won(product.get("base_price")), size=30, bold=True, color=WHITE)
        moq = int(product.get("moq") or 0)
        base = int(product.get("base_price") or 0)
        _text(
            slide,
            card_left + Inches(0.3),
            Inches(3.5),
            card_width - Inches(0.6),
            Inches(0.6),
            f"MOQ {moq:,}개 기준\n약 {_won(moq * base)} (부가세 별도)",
            size=11,
            color=RGBColor(0xDC, 0xE5, 0xF7),
            line_spacing=1.4,
        )

        note = product.get("note") or ""
        _text(slide, MARGIN, Inches(6.0), Inches(7.8), Inches(0.9), note or "인쇄 시안 확인 후 제작이 진행됩니다.", size=11.5, color=MUTED, line_spacing=1.4)
    return page


def _quote_summary_slides(prs, *, quote: dict, supplier: dict, page_start: int) -> int:
    headers = ["No", "품명", "규격", "인쇄", "수량", "단가", "공급가액"]
    widths = [0.5, 2.6, 2.2, 1.7, 0.9, 1.5, 1.7]
    pages = _chunks(quote.get("items") or [], 7)
    page = page_start
    for index, chunk in enumerate(pages, start=1):
        slide = _blank_slide(prs)
        suffix = f" ({index}/{len(pages)})" if len(pages) > 1 else ""
        _header(slide, f"견적 요약{suffix}", f"견적번호 {quote.get('quote_no', '')} · 견적일 {quote.get('quote_date', '')}")
        _footer(slide, supplier.get("supplier_name", ""), str(page))
        page += 1
        rows = []
        for order, item in enumerate(chunk, start=1 + (index - 1) * 7):
            rows.append(
                [
                    order,
                    item.get("name", ""),
                    item.get("spec", "") or "-",
                    item.get("print_method", "") or "-",
                    f"{int(item.get('quantity') or 0):,}",
                    _won(item.get("unit_price")),
                    _won(item.get("supply_amount")),
                ]
            )
        _table(slide, headers, rows, widths=widths, top=Inches(1.78), font_size=10.5, row_height=0.42)

        box_top = Inches(6.2)
        _text(slide, Inches(8.1), box_top, Inches(1.9), Inches(0.32), "공급가액", size=11, color=MUTED)
        _text(slide, Inches(9.9), box_top, Inches(2.6), Inches(0.32), _won(quote.get("supply_total")), size=12, bold=True, color=INK)
        _text(slide, Inches(8.1), box_top + Inches(0.3), Inches(1.9), Inches(0.32), "부가세 (10%)", size=11, color=MUTED)
        _text(slide, Inches(9.9), box_top + Inches(0.3), Inches(2.6), Inches(0.32), _won(quote.get("vat_total")), size=12, bold=True, color=INK)
        _text(slide, Inches(8.1), box_top + Inches(0.62), Inches(1.9), Inches(0.36), "총합계", size=12, bold=True, color=NAVY)
        _text(slide, Inches(9.9), box_top + Inches(0.62), Inches(2.6), Inches(0.36), _won(quote.get("grand_total")), size=15, bold=True, color=BLUE)
        _text(slide, MARGIN, Inches(6.35), Inches(6.0), Inches(0.6), "수량·사양 확정 후 최종 견적이 확정됩니다.", size=10, color=MUTED)
    return page


def _schedule_slide(prs, *, products: Sequence[dict], supplier: dict, page: int):
    slide = _blank_slide(prs)
    _header(slide, "진행 일정", "시안 확인부터 출고·납품까지의 표준 일정입니다.")
    _footer(slide, supplier.get("supplier_name", ""), str(page))

    lead_days = max([int(product.get("lead_days") or 0) for product in products] or [7]) or 7
    sample = 2
    steps = [
        ("시안 확인", f"D+{sample}", "로고·인쇄 시안 확인 및 수정"),
        ("인쇄 제작", f"D+{sample + lead_days}", f"약 {lead_days}일 소요"),
        ("검수·포장", f"D+{sample + lead_days + 1}", "품질 검수 및 개별 포장"),
        ("출고·납품", f"D+{sample + lead_days + 2}", "지정 장소로 납품"),
    ]
    start_left = MARGIN
    gap = Inches(0.25)
    box_width = (CONTENT_WIDTH - gap * 3) / 4
    for index, (name, day, detail) in enumerate(steps):
        left = start_left + (box_width + gap) * index
        _rect(slide, left, Inches(2.15), box_width, Inches(2.55), LIGHT, LINE)
        _rect(slide, left, Inches(2.15), box_width, Inches(0.1), BLUE)
        _text(slide, left + Inches(0.25), Inches(2.4), box_width - Inches(0.5), Inches(0.3), f"STEP {index + 1}", size=10, bold=True, color=BLUE)
        _text(slide, left + Inches(0.25), Inches(2.75), box_width - Inches(0.5), Inches(0.45), name, size=16, bold=True, color=NAVY)
        _text(slide, left + Inches(0.25), Inches(3.3), box_width - Inches(0.5), Inches(0.4), day, size=20, bold=True, color=INK)
        _text(slide, left + Inches(0.25), Inches(3.85), box_width - Inches(0.5), Inches(0.7), detail, size=10.5, color=MUTED, line_spacing=1.35)

    _text(
        slide,
        MARGIN,
        Inches(5.15),
        CONTENT_WIDTH,
        Inches(0.8),
        f"예상 총 소요 기간: 약 {sample + lead_days + 2}일 (영업일 기준)\n"
        "수량과 사양에 따라 일정이 달라질 수 있으며, 확정 시 상세 일정표를 함께 전달드립니다.",
        size=12,
        color=INK,
        line_spacing=1.5,
    )
    return page + 1


def _closing_slide(prs, *, client: dict, supplier: dict, page: int):
    slide = _blank_slide(prs)
    _rect(slide, 0, 0, SLIDE_WIDTH, SLIDE_HEIGHT, NAVY)
    _text(slide, MARGIN, Inches(1.7), Inches(11), Inches(0.5), "THANK YOU", size=14, bold=True, color=RGBColor(0x9D, 0xB8, 0xF0))
    _text(slide, MARGIN, Inches(2.3), Inches(11.5), Inches(1.1), "감사합니다", size=46, bold=True, color=WHITE)
    _text(
        slide,
        MARGIN,
        Inches(3.5),
        Inches(10.5),
        Inches(0.9),
        f"{client.get('name', '')}의 판촉물 제작을 함께 준비하겠습니다.\n궁금하신 점은 언제든 연락 주세요.",
        size=15,
        color=RGBColor(0xDC, 0xE5, 0xF7),
        line_spacing=1.5,
    )
    if client.get("contact_name"):
        _text(
            slide,
            MARGIN,
            Inches(4.35),
            Inches(10.5),
            Inches(0.4),
            f"받는 분: {client['contact_name']}" + (f" ({client['contact_email']})" if client.get("contact_email") else ""),
            size=12,
            color=WHITE,
        )
    _rect(slide, MARGIN, Inches(4.85), Inches(1.1), Inches(0.06), BLUE)
    contact = [
        supplier.get("supplier_name") or "",
        supplier.get("supplier_phone") or "",
        supplier.get("supplier_email") or "",
        supplier.get("supplier_address") or "",
    ]
    _text(slide, MARGIN, Inches(5.15), Inches(10.5), Inches(1.2), "\n".join(part for part in contact if part), size=12, color=WHITE, line_spacing=1.5)
    if supplier.get("supplier_bank"):
        _text(slide, MARGIN, Inches(6.5), Inches(10.5), Inches(0.4), f"입금 계좌: {supplier['supplier_bank']}", size=11, color=RGBColor(0xC7, 0xD5, 0xEE))
    _text(slide, SLIDE_WIDTH - MARGIN - Inches(1), SLIDE_HEIGHT - Inches(0.55), Inches(1), Inches(0.3), str(page), size=9, color=RGBColor(0x9D, 0xB8, 0xF0), align=PP_ALIGN.RIGHT)
    return slide


def build_proposal(
    *,
    title: str,
    client: dict,
    supplier: dict,
    purpose: str,
    date_text: str,
    products: Sequence[dict] | None = None,
    quote: dict | None = None,
) -> BytesIO:
    """제안서 프레젠테이션을 만들어 BytesIO로 돌려줍니다."""
    products = list(products or [])
    prs = Presentation()
    prs.slide_width = SLIDE_WIDTH
    prs.slide_height = SLIDE_HEIGHT

    display_date = _date_text(date_text)
    _cover(
        prs,
        title=title,
        client=client,
        supplier=supplier,
        date_text=display_date,
        product_count=len(products) or len((quote or {}).get("items") or []),
    )
    page = 2
    _summary(
        prs,
        title=title,
        client=client,
        supplier=supplier,
        purpose=purpose,
        products=products,
        quote=quote,
        date_text=display_date,
        page=str(page),
    )
    page += 1

    if products:
        page = _product_table_slides(prs, products=products, supplier=supplier, page_start=page)
        page = _product_detail_slides(prs, products=products, supplier=supplier, page_start=page)
    elif quote:
        page = _quote_summary_slides(prs, quote=quote, supplier=supplier, page_start=page)

    page = _schedule_slide(prs, products=products, supplier=supplier, page=page)
    _closing_slide(prs, client=client, supplier=supplier, page=page)

    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)
    return buffer


def build_from_payload(db, payload: dict) -> tuple[BytesIO, str]:
    """검증된 제안서 입력값으로 파일과 다운로드 이름을 만듭니다."""
    from . import repository

    client = repository.get_client(db, payload["client_id"])
    receiver = repository.resolve_quote_contact(
        db, payload["client_id"], payload.get("contact_id")
    )
    if receiver:
        client["contact_name"] = receiver["name"]
        client["contact_email"] = receiver["email"]
    supplier = repository.get_settings(db)
    for key, value in (payload.get("supplier") or {}).items():
        if value:
            supplier[key] = value

    products = [repository.get_product(db, product_id) for product_id in payload.get("product_ids") or []]
    quote = None
    if payload.get("quote_id"):
        quote_data = repository.get_quote(db, payload["quote_id"])
        version = quote_data["current"]
        quote = {
            "quote_no": quote_data["quote_no"],
            "quote_date": version["quote_date"],
            "items": version["items"],
            "supply_total": version["supply_total"],
            "vat_total": version["vat_total"],
            "grand_total": version["grand_total"],
        }
    buffer = build_proposal(
        title=payload["title"],
        client=client,
        supplier=supplier,
        purpose=payload.get("purpose", ""),
        date_text=date.today().isoformat(),
        products=products,
        quote=quote,
    )
    safe_name = "".join(ch for ch in client["name"] if ch not in '\\/:*?"<>|').strip() or "고객사"
    filename = f"제안서_{safe_name}_{date.today():%Y%m%d}.pptx"
    return buffer, filename
