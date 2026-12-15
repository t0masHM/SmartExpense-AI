from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


HEADER_FILL = PatternFill("solid", fgColor="143D36")
HEADER_FONT = Font(color="FFFFFF", bold=True, name="Calibri", size=11)
THIN = Border(
    left=Side(style="thin", color="E4DCD2"),
    right=Side(style="thin", color="E4DCD2"),
    top=Side(style="thin", color="E4DCD2"),
    bottom=Side(style="thin", color="E4DCD2"),
)
ZEBRA = PatternFill("solid", fgColor="F7F4EE")


def _headers(sheet, titles: list[str]) -> None:
    for column, title in enumerate(titles, start=1):
        cell = sheet.cell(1, column, title)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", horizontal="left")
        cell.border = THIN
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(titles))}1"
    sheet.freeze_panes = "A2"
    sheet.row_dimensions[1].height = 22
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.oddHeader.left.text = "SmartExpense AI"
    sheet.oddFooter.center.text = "Reporte de auditoría  ·  página &P"


def _widths(sheet, widths: list[int]) -> None:
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def _paint(cell, row_index: int) -> None:
    cell.border = THIN
    cell.font = Font(name="Calibri", size=10, color="1F1A17")
    cell.alignment = Alignment(vertical="center")
    if row_index % 2 == 0:
        cell.fill = ZEBRA


def build_workbook(receipts: list) -> bytes:
    book = Workbook()
    summary = book.active
    summary.title = "Resumen"
    titles = [
        "ID",
        "Cargada",
        "Usuario",
        "Archivo",
        "Comercio",
        "RUT",
        "Folio",
        "Fecha boleta",
        "Neto",
        "IVA",
        "Total",
        "Categoría",
        "Confianza",
        "Daño estimado",
        "Campos inferidos",
        "Estado",
    ]
    _headers(summary, titles)
    _widths(summary, [8, 20, 32, 28, 32, 16, 14, 16, 14, 14, 14, 20, 14, 16, 28, 14])

    for row_index, receipt in enumerate(receipts, start=2):
        inferred = receipt.inferred_fields or []
        values = [
            receipt.id,
            receipt.created_at.strftime("%Y-%m-%d %H:%M") if receipt.created_at else "",
            receipt.owner.email if receipt.owner else "",
            receipt.original_filename,
            receipt.merchant or "",
            receipt.rut or "",
            receipt.folio or "",
            receipt.issued_on.isoformat() if receipt.issued_on else "",
            float(receipt.net) if receipt.net is not None else None,
            float(receipt.tax) if receipt.tax is not None else None,
            float(receipt.total) if receipt.total is not None else None,
            receipt.category or "Sin categoría",
            float(receipt.confidence) if receipt.confidence is not None else None,
            float(receipt.damage_ratio) if receipt.damage_ratio is not None else None,
            ", ".join(inferred),
            receipt.status,
        ]
        for column, value in enumerate(values, start=1):
            cell = summary.cell(row_index, column, value)
            _paint(cell, row_index)
        for column in (9, 10, 11):
            summary.cell(row_index, column).number_format = '#,##0.00'
        summary.cell(row_index, 13).number_format = '0.0%'
        summary.cell(row_index, 14).number_format = '0.0%'

    detail = book.create_sheet("Items")
    _headers(detail, ["Boleta", "Comercio", "Descripción", "Monto"])
    _widths(detail, [12, 32, 48, 16])
    item_row = 2
    for receipt in receipts:
        for item in receipt.items or []:
            values = [receipt.id, receipt.merchant or "", item.get("description", ""), item.get("amount")]
            for column, value in enumerate(values, start=1):
                cell = detail.cell(item_row, column, value)
                _paint(cell, item_row)
            detail.cell(item_row, 4).number_format = '#,##0.00'
            item_row += 1

    trace = book.create_sheet("Trazabilidad")
    _headers(trace, ["Boleta", "Línea", "Texto leído", "Inferida"])
    _widths(trace, [12, 10, 88, 14])
    trace_row = 2
    for receipt in receipts:
        for line_number, line in enumerate(receipt.lines or [], start=1):
            text = line.get("text", "") if isinstance(line, dict) else str(line)
            inferred = bool(line.get("inferred")) if isinstance(line, dict) else False
            values = [receipt.id, line_number, text, "sí" if inferred else "no"]
            for column, value in enumerate(values, start=1):
                cell = trace.cell(trace_row, column, value)
                _paint(cell, trace_row)
            trace_row += 1

    notes = book.create_sheet("Notas")
    notes["A1"] = "SmartExpense AI — reporte para auditoría"
    notes["A1"].font = Font(bold=True, size=14, color="143D36", name="Calibri")
    notes["A3"] = (
        "Cada fila de Resumen es una boleta reconstruida. Confianza y daño estimado salen del OCR "
        "y de la máscara de zonas deterioradas. Un campo inferido fue completado o corregido "
        "(dígito verificador del RUT, carácter dañado o total calculado desde el detalle)."
    )
    notes["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    notes.row_dimensions[3].height = 48
    notes.column_dimensions["A"].width = 110
    notes["A5"] = "Este archivo apoya la revisión contable. No reemplaza el documento tributario original."

    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
