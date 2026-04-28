import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer


def _header_style():
    styles = getSampleStyleSheet()
    return ParagraphStyle('Header', parent=styles['Heading1'], fontSize=14, alignment=1)


def _normal_style():
    styles = getSampleStyleSheet()
    return styles['Normal']


def generar_pdf_comprobante(comp, detalles, empresa):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=1*cm, bottomMargin=1*cm)
    elements = []
    styles = getSampleStyleSheet()

    # Header
    elements.append(Paragraph(empresa.get('nombre', 'Empresa'), _header_style()))
    elements.append(Paragraph(f"NIT: {empresa.get('nit', '')} - {empresa.get('direccion', '')}", styles['Normal']))
    elements.append(Spacer(1, 0.5*cm))
    elements.append(Paragraph(f"COMPROBANTE DE {comp['tipo'].upper()}", ParagraphStyle('t', parent=styles['Heading2'], alignment=1)))
    elements.append(Spacer(1, 0.3*cm))

    # Info
    info_data = [
        ['N\u00b0 Comprobante:', comp['numero'], 'Fecha:', comp['fecha']],
        ['Estado:', comp.get('estado', ''), 'Elaborado por:', comp.get('usuario_nombre', '')],
    ]
    info_table = Table(info_data, colWidths=[3*cm, 5*cm, 3*cm, 5*cm])
    info_table.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 0.3*cm))

    if comp.get('glosa'):
        elements.append(Paragraph(f"<b>Glosa:</b> {comp['glosa']}", styles['Normal']))
        elements.append(Spacer(1, 0.3*cm))

    # Detail table
    data = [['Codigo', 'Cuenta', 'Glosa', 'Debe', 'Haber']]
    for d in detalles:
        data.append([
            d['cuenta_codigo'],
            d['cuenta_nombre'],
            d.get('glosa', ''),
            f"{d['debe']:,.2f}" if d['debe'] else '',
            f"{d['haber']:,.2f}" if d['haber'] else '',
        ])
    data.append(['', '', 'TOTALES', f"{comp['total_debe']:,.2f}", f"{comp['total_haber']:,.2f}"])

    table = Table(data, colWidths=[2.5*cm, 5*cm, 4*cm, 3*cm, 3*cm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ALIGN', (3, 0), (4, -1), 'RIGHT'),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 2*cm))

    # Signatures
    sig_data = [
        ['_______________________', '_______________________', '_______________________'],
        ['Elaborado por', 'Revisado por', 'Aprobado por'],
    ]
    sig_table = Table(sig_data, colWidths=[5.5*cm, 5.5*cm, 5.5*cm])
    sig_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 1), (-1, 1), 2),
    ]))
    elements.append(sig_table)

    doc.build(elements)
    buffer.seek(0)
    return buffer


def generar_pdf_libro_diario(asientos, empresa):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), topMargin=1*cm, bottomMargin=1*cm)
    elements = []
    styles = getSampleStyleSheet()

    elements.append(Paragraph(empresa.get('nombre', 'Empresa'), _header_style()))
    elements.append(Paragraph('LIBRO DIARIO', ParagraphStyle('t', parent=styles['Heading2'], alignment=1)))
    elements.append(Spacer(1, 0.5*cm))

    data = [['Fecha', 'N\u00b0 Comp.', 'Codigo', 'Cuenta', 'Glosa', 'Debe', 'Haber']]
    total_debe = 0
    total_haber = 0
    for a in asientos:
        data.append([
            a['fecha'], a['numero'], a['cuenta_codigo'],
            a['cuenta_nombre'][:30], a.get('det_glosa', '')[:30],
            f"{a['debe']:,.2f}" if a['debe'] else '',
            f"{a['haber']:,.2f}" if a['haber'] else '',
        ])
        total_debe += a['debe']
        total_haber += a['haber']
    data.append(['', '', '', '', 'TOTALES', f'{total_debe:,.2f}', f'{total_haber:,.2f}'])

    table = Table(data, colWidths=[2.5*cm, 3*cm, 2.5*cm, 4.5*cm, 5*cm, 3*cm, 3*cm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ALIGN', (5, 0), (6, -1), 'RIGHT'),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
    ]))
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)
    return buffer


def generar_pdf_balance(activos, pasivos, patrimonio, empresa, fecha):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=1*cm, bottomMargin=1*cm)
    elements = []
    styles = getSampleStyleSheet()

    elements.append(Paragraph(empresa.get('nombre', 'Empresa'), _header_style()))
    elements.append(Paragraph('BALANCE GENERAL', ParagraphStyle('t', parent=styles['Heading2'], alignment=1)))
    elements.append(Paragraph(f'Al {fecha}', ParagraphStyle('t', parent=styles['Normal'], alignment=1)))
    elements.append(Spacer(1, 0.5*cm))

    def build_section(title, items, total):
        data = [[title, '']]
        for item in items:
            indent = '  ' * (item['nivel'] - 1)
            data.append([f"{indent}{item['codigo']} {item['nombre']}", f"{item['saldo']:,.2f}"])
        data.append([f'TOTAL {title.upper()}', f'{total:,.2f}'])
        return data

    all_data = []
    all_data.extend(build_section('ACTIVOS', activos, sum(c['saldo'] for c in activos if c['nivel'] == 3)))
    all_data.append(['', ''])
    all_data.extend(build_section('PASIVOS', pasivos, sum(c['saldo'] for c in pasivos if c['nivel'] == 3)))
    all_data.append(['', ''])
    all_data.extend(build_section('PATRIMONIO', patrimonio, sum(c['saldo'] for c in patrimonio if c['nivel'] == 3)))

    table = Table(all_data, colWidths=[12*cm, 4*cm])
    style_commands = [
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
    ]
    # Bold section headers and totals
    for i, row in enumerate(all_data):
        if row[0] in ('ACTIVOS', 'PASIVOS', 'PATRIMONIO') or row[0].startswith('TOTAL'):
            style_commands.append(('FONTNAME', (0, i), (-1, i), 'Helvetica-Bold'))
            style_commands.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#ecf0f1')))

    table.setStyle(TableStyle(style_commands))
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)
    return buffer
