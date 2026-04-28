from openpyxl import load_workbook
from datetime import datetime


def importar_cuentas_excel(conn, archivo):
    """Import accounts from Excel file.

    Expected columns: Codigo | Nombre | Tipo | Nivel | Glosa
    """
    wb = load_workbook(archivo, read_only=True)
    ws = wb.active
    count = 0
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    for row in rows:
        if not row or not row[0]:
            continue
        codigo = str(row[0]).strip()
        nombre = str(row[1]).strip() if row[1] else ''
        tipo = str(row[2]).strip() if row[2] else 'Activo'
        nivel = int(row[3]) if row[3] else 1
        glosa = str(row[4]).strip() if len(row) > 4 and row[4] else ''

        if not codigo or not nombre:
            continue
        if tipo not in ('Activo', 'Pasivo', 'Patrimonio', 'Ingreso', 'Gasto'):
            continue

        existing = conn.execute("SELECT id FROM cuentas WHERE codigo = ?", (codigo,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE cuentas SET nombre=?, tipo=?, nivel=?, glosa=? WHERE codigo=?",
                (nombre, tipo, nivel, glosa, codigo)
            )
        else:
            conn.execute(
                "INSERT INTO cuentas (codigo, nombre, tipo, nivel, glosa) VALUES (?,?,?,?,?)",
                (codigo, nombre, tipo, nivel, glosa)
            )
        count += 1
    conn.commit()
    wb.close()
    return count


def importar_comprobantes_excel(conn, archivo, usuario_id):
    """Import vouchers from Excel file.

    Expected columns: Fecha | Tipo | Glosa | Cuenta_Codigo | Glosa_Detalle | Debe | Haber
    Rows with the same Fecha+Tipo+Glosa are grouped into a single voucher.
    """
    wb = load_workbook(archivo, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(min_row=2, values_only=True))

    grupos = {}
    for row in rows:
        if not row or not row[0]:
            continue
        fecha = row[0]
        if isinstance(fecha, datetime):
            fecha = fecha.strftime('%Y-%m-%d')
        else:
            fecha = str(fecha).strip()
        tipo = str(row[1]).strip() if row[1] else 'Diario'
        glosa = str(row[2]).strip() if row[2] else ''
        cuenta_codigo = str(row[3]).strip() if row[3] else ''
        glosa_det = str(row[4]).strip() if len(row) > 4 and row[4] else ''
        debe = float(row[5]) if len(row) > 5 and row[5] else 0.0
        haber = float(row[6]) if len(row) > 6 and row[6] else 0.0

        key = f"{fecha}|{tipo}|{glosa}"
        if key not in grupos:
            grupos[key] = {'fecha': fecha, 'tipo': tipo, 'glosa': glosa, 'detalles': []}
        grupos[key]['detalles'].append({
            'cuenta_codigo': cuenta_codigo,
            'glosa': glosa_det,
            'debe': debe,
            'haber': haber
        })

    count = 0
    cursor = conn.cursor()
    for grupo in grupos.values():
        total_debe = sum(d['debe'] for d in grupo['detalles'])
        total_haber = sum(d['haber'] for d in grupo['detalles'])
        if abs(total_debe - total_haber) > 0.01:
            continue

        prefijos = {'Ingreso': 'CI', 'Egreso': 'CE', 'Diario': 'CD'}
        prefijo = prefijos.get(grupo['tipo'], 'CD')
        year = datetime.now().year
        last = cursor.execute(
            "SELECT numero FROM comprobantes WHERE numero LIKE ? ORDER BY id DESC LIMIT 1",
            (f'{prefijo}-{year}-%',)
        ).fetchone()
        if last:
            parts = last['numero'].split('-')
            seq = int(parts[-1]) + 1
        else:
            seq = 1
        numero = f'{prefijo}-{year}-{seq:04d}'

        cursor.execute(
            "INSERT INTO comprobantes (numero, fecha, tipo, glosa, total_debe, total_haber, estado, usuario_id) VALUES (?,?,?,?,?,?,?,?)",
            (numero, grupo['fecha'], grupo['tipo'], grupo['glosa'], total_debe, total_haber, 'aprobado', usuario_id)
        )
        comp_id = cursor.lastrowid
        for det in grupo['detalles']:
            cuenta = cursor.execute(
                "SELECT id FROM cuentas WHERE codigo = ?", (det['cuenta_codigo'],)
            ).fetchone()
            if cuenta:
                cursor.execute(
                    "INSERT INTO detalle_comprobante (comprobante_id, cuenta_id, glosa, debe, haber) VALUES (?,?,?,?,?)",
                    (comp_id, cuenta['id'], det['glosa'], det['debe'], det['haber'])
                )
        count += 1

    conn.commit()
    wb.close()
    return count
