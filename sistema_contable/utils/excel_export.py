import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


HEADER_FILL = PatternFill(start_color='2C3E50', end_color='2C3E50', fill_type='solid')
HEADER_FONT = Font(bold=True, color='FFFFFF', size=10)
TOTAL_FILL = PatternFill(start_color='ECF0F1', end_color='ECF0F1', fill_type='solid')
BOLD_FONT = Font(bold=True, size=10)
THIN_BORDER = Border(
    left=Side(style='thin'), right=Side(style='thin'),
    top=Side(style='thin'), bottom=Side(style='thin')
)


def _apply_header(ws, row, cols):
    for col_idx, header in enumerate(cols, 1):
        cell = ws.cell(row=row, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal='center')


def exportar_libro_diario(asientos):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Libro Diario'

    headers = ['Fecha', 'N Comprobante', 'Codigo', 'Cuenta', 'Glosa', 'Debe', 'Haber']
    _apply_header(ws, 1, headers)

    total_debe = 0
    total_haber = 0
    for i, a in enumerate(asientos, 2):
        ws.cell(row=i, column=1, value=a['fecha']).border = THIN_BORDER
        ws.cell(row=i, column=2, value=a['numero']).border = THIN_BORDER
        ws.cell(row=i, column=3, value=a['cuenta_codigo']).border = THIN_BORDER
        ws.cell(row=i, column=4, value=a['cuenta_nombre']).border = THIN_BORDER
        ws.cell(row=i, column=5, value=a.get('det_glosa', '')).border = THIN_BORDER
        cell_d = ws.cell(row=i, column=6, value=a['debe'])
        cell_d.number_format = '#,##0.00'
        cell_d.border = THIN_BORDER
        cell_h = ws.cell(row=i, column=7, value=a['haber'])
        cell_h.number_format = '#,##0.00'
        cell_h.border = THIN_BORDER
        total_debe += a['debe']
        total_haber += a['haber']

    total_row = len(asientos) + 2
    ws.cell(row=total_row, column=5, value='TOTALES').font = BOLD_FONT
    ws.cell(row=total_row, column=6, value=total_debe).font = BOLD_FONT
    ws.cell(row=total_row, column=6).number_format = '#,##0.00'
    ws.cell(row=total_row, column=7, value=total_haber).font = BOLD_FONT
    ws.cell(row=total_row, column=7).number_format = '#,##0.00'
    for c in range(1, 8):
        ws.cell(row=total_row, column=c).fill = TOTAL_FILL
        ws.cell(row=total_row, column=c).border = THIN_BORDER

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 30)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def exportar_libro_mayor(cuenta, movimientos):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Libro Mayor'

    ws.cell(row=1, column=1, value=f"Cuenta: {cuenta['codigo']} - {cuenta['nombre']}").font = BOLD_FONT
    ws.cell(row=2, column=1, value=f"Tipo: {cuenta['tipo']}").font = BOLD_FONT

    headers = ['Fecha', 'N Comprobante', 'Glosa', 'Debe', 'Haber', 'Saldo']
    _apply_header(ws, 4, headers)

    for i, m in enumerate(movimientos, 5):
        ws.cell(row=i, column=1, value=m['fecha']).border = THIN_BORDER
        ws.cell(row=i, column=2, value=m['numero']).border = THIN_BORDER
        ws.cell(row=i, column=3, value=m.get('glosa', '')).border = THIN_BORDER
        ws.cell(row=i, column=4, value=m['debe']).border = THIN_BORDER
        ws.cell(row=i, column=4).number_format = '#,##0.00'
        ws.cell(row=i, column=5, value=m['haber']).border = THIN_BORDER
        ws.cell(row=i, column=5).number_format = '#,##0.00'
        ws.cell(row=i, column=6, value=m['saldo']).border = THIN_BORDER
        ws.cell(row=i, column=6).number_format = '#,##0.00'

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 30)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
