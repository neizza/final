import os
import io
import sqlite3
from datetime import datetime, date
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, g, send_file, jsonify, make_response
)
from werkzeug.security import generate_password_hash, check_password_hash

from config import SECRET_KEY, DATABASE
from database import get_db, init_db

app = Flask(__name__)
app.secret_key = SECRET_KEY


# ---------------------------------------------------------------------------
# Database helper
# ---------------------------------------------------------------------------
@app.teardown_appcontext
def close_db(error):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def db():
    if '_database' not in dir(g) or g._database is None:
        g._database = get_db()
    return g._database


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Debe iniciar sesion para acceder.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Debe iniciar sesion para acceder.', 'warning')
            return redirect(url_for('login'))
        if session.get('user_rol') != 'admin':
            flash('No tiene permisos para acceder a esta seccion.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


def get_empresa():
    row = db().execute("SELECT * FROM empresa LIMIT 1").fetchone()
    return dict(row) if row else {}


# ---------------------------------------------------------------------------
# Context processor
# ---------------------------------------------------------------------------
@app.context_processor
def inject_globals():
    empresa = {}
    try:
        empresa = get_empresa()
    except Exception:
        pass
    return {
        'empresa': empresa,
        'current_user': session.get('user_nombre', ''),
        'current_rol': session.get('user_rol', ''),
        'now': datetime.now()
    }


# ============================= AUTH ========================================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = db().execute(
            "SELECT * FROM usuarios WHERE username = ? AND activo = 1",
            (username,)
        ).fetchone()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['user_nombre'] = user['nombre']
            session['user_rol'] = user['rol']
            flash(f'Bienvenido, {user["nombre"]}', 'success')
            return redirect(url_for('dashboard'))
        flash('Usuario o contrasena incorrectos.', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Sesion cerrada correctamente.', 'info')
    return redirect(url_for('login'))


# ============================= DASHBOARD ===================================
@app.route('/')
@login_required
def dashboard():
    conn = db()
    total_cuentas = conn.execute("SELECT COUNT(*) as c FROM cuentas WHERE activa=1").fetchone()['c']
    total_comprobantes = conn.execute("SELECT COUNT(*) as c FROM comprobantes").fetchone()['c']
    total_debe = conn.execute("SELECT COALESCE(SUM(total_debe),0) as s FROM comprobantes WHERE estado='aprobado'").fetchone()['s']
    total_haber = conn.execute("SELECT COALESCE(SUM(total_haber),0) as s FROM comprobantes WHERE estado='aprobado'").fetchone()['s']
    ultimos = conn.execute(
        "SELECT * FROM comprobantes ORDER BY fecha DESC, id DESC LIMIT 5"
    ).fetchall()
    return render_template('dashboard.html',
                           total_cuentas=total_cuentas,
                           total_comprobantes=total_comprobantes,
                           total_debe=total_debe,
                           total_haber=total_haber,
                           ultimos=ultimos)


# ========================= PLAN DE CUENTAS =================================
@app.route('/cuentas')
@login_required
def cuentas_lista():
    buscar = request.args.get('buscar', '').strip()
    tipo_filtro = request.args.get('tipo', '').strip()
    query = "SELECT c.*, p.codigo as padre_codigo, p.nombre as padre_nombre FROM cuentas c LEFT JOIN cuentas p ON c.cuenta_padre_id = p.id WHERE c.activa = 1"
    params = []
    if buscar:
        query += " AND (c.codigo LIKE ? OR c.nombre LIKE ?)"
        params.extend([f'%{buscar}%', f'%{buscar}%'])
    if tipo_filtro:
        query += " AND c.tipo = ?"
        params.append(tipo_filtro)
    query += " ORDER BY c.codigo"
    cuentas = db().execute(query, params).fetchall()
    return render_template('cuentas/lista.html', cuentas=cuentas, buscar=buscar, tipo_filtro=tipo_filtro)


@app.route('/cuentas/crear', methods=['GET', 'POST'])
@login_required
def cuentas_crear():
    conn = db()
    if request.method == 'POST':
        codigo = request.form.get('codigo', '').strip()
        nombre = request.form.get('nombre', '').strip()
        tipo = request.form.get('tipo', '').strip()
        nivel = int(request.form.get('nivel', 1))
        cuenta_padre_id = request.form.get('cuenta_padre_id', '').strip()
        glosa = request.form.get('glosa', '').strip()

        errors = _validar_cuenta(conn, codigo, nombre, tipo, nivel, cuenta_padre_id)
        if errors:
            for e in errors:
                flash(e, 'danger')
            padres = conn.execute("SELECT id, codigo, nombre FROM cuentas WHERE activa=1 ORDER BY codigo").fetchall()
            return render_template('cuentas/crear.html', padres=padres)

        padre_id = int(cuenta_padre_id) if cuenta_padre_id else None
        conn.execute(
            "INSERT INTO cuentas (codigo, nombre, tipo, nivel, cuenta_padre_id, glosa) VALUES (?,?,?,?,?,?)",
            (codigo, nombre, tipo, nivel, padre_id, glosa)
        )
        conn.commit()
        flash('Cuenta creada exitosamente.', 'success')
        return redirect(url_for('cuentas_lista'))

    padres = conn.execute("SELECT id, codigo, nombre FROM cuentas WHERE activa=1 ORDER BY codigo").fetchall()
    return render_template('cuentas/crear.html', padres=padres)


@app.route('/cuentas/editar/<int:cuenta_id>', methods=['GET', 'POST'])
@login_required
def cuentas_editar(cuenta_id):
    conn = db()
    cuenta = conn.execute("SELECT * FROM cuentas WHERE id = ?", (cuenta_id,)).fetchone()
    if not cuenta:
        flash('Cuenta no encontrada.', 'danger')
        return redirect(url_for('cuentas_lista'))

    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        tipo = request.form.get('tipo', '').strip()
        nivel = int(request.form.get('nivel', 1))
        cuenta_padre_id = request.form.get('cuenta_padre_id', '').strip()
        glosa = request.form.get('glosa', '').strip()

        if not nombre:
            flash('El nombre es obligatorio.', 'danger')
        else:
            padre_id = int(cuenta_padre_id) if cuenta_padre_id else None
            conn.execute(
                "UPDATE cuentas SET nombre=?, tipo=?, nivel=?, cuenta_padre_id=?, glosa=? WHERE id=?",
                (nombre, tipo, nivel, padre_id, glosa, cuenta_id)
            )
            conn.commit()
            flash('Cuenta actualizada exitosamente.', 'success')
            return redirect(url_for('cuentas_lista'))

    padres = conn.execute("SELECT id, codigo, nombre FROM cuentas WHERE activa=1 AND id != ? ORDER BY codigo", (cuenta_id,)).fetchall()
    return render_template('cuentas/editar.html', cuenta=cuenta, padres=padres)


@app.route('/cuentas/eliminar/<int:cuenta_id>', methods=['POST'])
@login_required
def cuentas_eliminar(cuenta_id):
    conn = db()
    # Check if account is used in any voucher detail
    used = conn.execute("SELECT COUNT(*) as c FROM detalle_comprobante WHERE cuenta_id = ?", (cuenta_id,)).fetchone()['c']
    if used > 0:
        flash('No se puede eliminar: la cuenta tiene movimientos contables.', 'danger')
        return redirect(url_for('cuentas_lista'))
    # Check if it has children
    children = conn.execute("SELECT COUNT(*) as c FROM cuentas WHERE cuenta_padre_id = ? AND activa=1", (cuenta_id,)).fetchone()['c']
    if children > 0:
        flash('No se puede eliminar: la cuenta tiene subcuentas.', 'danger')
        return redirect(url_for('cuentas_lista'))
    conn.execute("UPDATE cuentas SET activa = 0 WHERE id = ?", (cuenta_id,))
    conn.commit()
    flash('Cuenta eliminada.', 'success')
    return redirect(url_for('cuentas_lista'))


def _validar_cuenta(conn, codigo, nombre, tipo, nivel, cuenta_padre_id):
    errors = []
    if not codigo:
        errors.append('El codigo es obligatorio.')
    elif len(codigo) > 10:
        errors.append('El codigo no puede tener mas de 10 digitos.')
    elif not codigo.isdigit():
        errors.append('El codigo debe contener solo digitos.')
    else:
        existing = conn.execute("SELECT id FROM cuentas WHERE codigo = ?", (codigo,)).fetchone()
        if existing:
            errors.append('Ya existe una cuenta con ese codigo.')
    if not nombre:
        errors.append('El nombre es obligatorio.')
    if tipo not in ('Activo', 'Pasivo', 'Patrimonio', 'Ingreso', 'Gasto'):
        errors.append('Tipo de cuenta invalido.')
    if nivel < 1 or nivel > 5:
        errors.append('El nivel debe estar entre 1 y 5.')
    # Validate code length matches level
    expected_lengths = {1: 1, 2: 2, 3: 4, 4: 6, 5: 10}
    if codigo and codigo.isdigit() and len(codigo) != expected_lengths.get(nivel, 0):
        errors.append(f'Para nivel {nivel}, el codigo debe tener {expected_lengths.get(nivel)} digitos.')
    return errors


# ========================= COMPROBANTES ====================================
@app.route('/comprobantes')
@login_required
def comprobantes_lista():
    tipo_filtro = request.args.get('tipo', '').strip()
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    query = "SELECT c.*, u.nombre as usuario_nombre FROM comprobantes c LEFT JOIN usuarios u ON c.usuario_id = u.id WHERE 1=1"
    params = []
    if tipo_filtro:
        query += " AND c.tipo = ?"
        params.append(tipo_filtro)
    if fecha_desde:
        query += " AND c.fecha >= ?"
        params.append(fecha_desde)
    if fecha_hasta:
        query += " AND c.fecha <= ?"
        params.append(fecha_hasta)
    query += " ORDER BY c.fecha DESC, c.id DESC"
    comprobantes = db().execute(query, params).fetchall()
    return render_template('comprobantes/lista.html', comprobantes=comprobantes,
                           tipo_filtro=tipo_filtro, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)


@app.route('/comprobantes/crear', methods=['GET', 'POST'])
@login_required
def comprobantes_crear():
    conn = db()
    if request.method == 'POST':
        fecha = request.form.get('fecha', '').strip()
        tipo = request.form.get('tipo', '').strip()
        glosa = request.form.get('glosa', '').strip()

        # Get detail lines
        cuentas_ids = request.form.getlist('cuenta_id[]')
        glosas_det = request.form.getlist('glosa_det[]')
        debes = request.form.getlist('debe[]')
        haberes = request.form.getlist('haber[]')

        errors = []
        if not fecha:
            errors.append('La fecha es obligatoria.')
        if tipo not in ('Ingreso', 'Egreso', 'Diario'):
            errors.append('Tipo de comprobante invalido.')
        if not cuentas_ids or len(cuentas_ids) < 2:
            errors.append('Debe incluir al menos 2 lineas de detalle.')

        total_debe = 0.0
        total_haber = 0.0
        detalles = []
        for i in range(len(cuentas_ids)):
            if not cuentas_ids[i]:
                continue
            d = float(debes[i]) if debes[i] else 0.0
            h = float(haberes[i]) if haberes[i] else 0.0
            if d == 0 and h == 0:
                continue
            if d < 0 or h < 0:
                errors.append('Los montos no pueden ser negativos.')
                break
            total_debe += d
            total_haber += h
            detalles.append({
                'cuenta_id': int(cuentas_ids[i]),
                'glosa': glosas_det[i] if i < len(glosas_det) else '',
                'debe': d,
                'haber': h
            })

        if abs(total_debe - total_haber) > 0.009:
            errors.append(f'Debe ({total_debe:.2f}) y Haber ({total_haber:.2f}) deben ser iguales.')

        if not detalles:
            errors.append('Debe incluir al menos una linea con monto.')

        if errors:
            for e in errors:
                flash(e, 'danger')
            cuentas = conn.execute(
                "SELECT id, codigo, nombre FROM cuentas WHERE activa=1 ORDER BY codigo"
            ).fetchall()
            return render_template('comprobantes/crear.html', cuentas=cuentas)

        # Generate voucher number
        numero = _generar_numero_comprobante(conn, tipo)

        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO comprobantes (numero, fecha, tipo, glosa, total_debe, total_haber, estado, usuario_id) VALUES (?,?,?,?,?,?,?,?)",
            (numero, fecha, tipo, glosa, total_debe, total_haber, 'aprobado', session['user_id'])
        )
        comprobante_id = cursor.lastrowid
        for det in detalles:
            cursor.execute(
                "INSERT INTO detalle_comprobante (comprobante_id, cuenta_id, glosa, debe, haber) VALUES (?,?,?,?,?)",
                (comprobante_id, det['cuenta_id'], det['glosa'], det['debe'], det['haber'])
            )
        conn.commit()
        flash(f'Comprobante {numero} creado exitosamente.', 'success')
        return redirect(url_for('comprobantes_ver', comprobante_id=comprobante_id))

    cuentas = conn.execute("SELECT id, codigo, nombre FROM cuentas WHERE activa=1 ORDER BY codigo").fetchall()
    return render_template('comprobantes/crear.html', cuentas=cuentas)


@app.route('/comprobantes/<int:comprobante_id>')
@login_required
def comprobantes_ver(comprobante_id):
    conn = db()
    comp = conn.execute(
        "SELECT c.*, u.nombre as usuario_nombre FROM comprobantes c LEFT JOIN usuarios u ON c.usuario_id = u.id WHERE c.id = ?",
        (comprobante_id,)
    ).fetchone()
    if not comp:
        flash('Comprobante no encontrado.', 'danger')
        return redirect(url_for('comprobantes_lista'))
    detalles = conn.execute(
        "SELECT d.*, ct.codigo as cuenta_codigo, ct.nombre as cuenta_nombre FROM detalle_comprobante d JOIN cuentas ct ON d.cuenta_id = ct.id WHERE d.comprobante_id = ? ORDER BY d.id",
        (comprobante_id,)
    ).fetchall()
    return render_template('comprobantes/ver.html', comp=comp, detalles=detalles)


@app.route('/comprobantes/<int:comprobante_id>/imprimir')
@login_required
def comprobantes_imprimir(comprobante_id):
    conn = db()
    comp = conn.execute(
        "SELECT c.*, u.nombre as usuario_nombre FROM comprobantes c LEFT JOIN usuarios u ON c.usuario_id = u.id WHERE c.id = ?",
        (comprobante_id,)
    ).fetchone()
    if not comp:
        flash('Comprobante no encontrado.', 'danger')
        return redirect(url_for('comprobantes_lista'))
    detalles = conn.execute(
        "SELECT d.*, ct.codigo as cuenta_codigo, ct.nombre as cuenta_nombre FROM detalle_comprobante d JOIN cuentas ct ON d.cuenta_id = ct.id WHERE d.comprobante_id = ? ORDER BY d.id",
        (comprobante_id,)
    ).fetchall()
    empresa = get_empresa()
    return render_template('comprobantes/imprimir.html', comp=comp, detalles=detalles, empresa=empresa)


@app.route('/comprobantes/<int:comprobante_id>/pdf')
@login_required
def comprobantes_pdf(comprobante_id):
    from utils.pdf_generator import generar_pdf_comprobante
    conn = db()
    comp = conn.execute(
        "SELECT c.*, u.nombre as usuario_nombre FROM comprobantes c LEFT JOIN usuarios u ON c.usuario_id = u.id WHERE c.id = ?",
        (comprobante_id,)
    ).fetchone()
    if not comp:
        flash('Comprobante no encontrado.', 'danger')
        return redirect(url_for('comprobantes_lista'))
    detalles = conn.execute(
        "SELECT d.*, ct.codigo as cuenta_codigo, ct.nombre as cuenta_nombre FROM detalle_comprobante d JOIN cuentas ct ON d.cuenta_id = ct.id WHERE d.comprobante_id = ? ORDER BY d.id",
        (comprobante_id,)
    ).fetchall()
    empresa = get_empresa()
    pdf_buffer = generar_pdf_comprobante(dict(comp), [dict(d) for d in detalles], empresa)
    return send_file(pdf_buffer, mimetype='application/pdf',
                     download_name=f'comprobante_{comp["numero"]}.pdf', as_attachment=False)


@app.route('/comprobantes/<int:comprobante_id>/anular', methods=['POST'])
@login_required
def comprobantes_anular(comprobante_id):
    conn = db()
    conn.execute("UPDATE comprobantes SET estado = 'anulado' WHERE id = ?", (comprobante_id,))
    conn.commit()
    flash('Comprobante anulado.', 'success')
    return redirect(url_for('comprobantes_ver', comprobante_id=comprobante_id))


def _generar_numero_comprobante(conn, tipo):
    prefijos = {'Ingreso': 'CI', 'Egreso': 'CE', 'Diario': 'CD'}
    prefijo = prefijos.get(tipo, 'CD')
    year = datetime.now().year
    last = conn.execute(
        "SELECT numero FROM comprobantes WHERE numero LIKE ? ORDER BY id DESC LIMIT 1",
        (f'{prefijo}-{year}-%',)
    ).fetchone()
    if last:
        parts = last['numero'].split('-')
        seq = int(parts[-1]) + 1
    else:
        seq = 1
    return f'{prefijo}-{year}-{seq:04d}'


# ========================= LIBRO DIARIO ====================================
@app.route('/libro-diario')
@login_required
def libro_diario():
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    query = """
        SELECT c.id as comp_id, c.numero, c.fecha, c.tipo, c.glosa as comp_glosa,
               d.id as det_id, d.glosa as det_glosa, d.debe, d.haber,
               ct.codigo as cuenta_codigo, ct.nombre as cuenta_nombre
        FROM comprobantes c
        JOIN detalle_comprobante d ON c.id = d.comprobante_id
        JOIN cuentas ct ON d.cuenta_id = ct.id
        WHERE c.estado = 'aprobado'
    """
    params = []
    if fecha_desde:
        query += " AND c.fecha >= ?"
        params.append(fecha_desde)
    if fecha_hasta:
        query += " AND c.fecha <= ?"
        params.append(fecha_hasta)
    query += " ORDER BY c.fecha, c.id, d.id"
    asientos = db().execute(query, params).fetchall()

    total_debe = sum(a['debe'] for a in asientos)
    total_haber = sum(a['haber'] for a in asientos)

    return render_template('reportes/libro_diario.html', asientos=asientos,
                           total_debe=total_debe, total_haber=total_haber,
                           fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)


# ========================= LIBRO MAYOR =====================================
@app.route('/libro-mayor')
@login_required
def libro_mayor():
    cuenta_id = request.args.get('cuenta_id', '').strip()
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    conn = db()
    cuentas = conn.execute("SELECT id, codigo, nombre FROM cuentas WHERE activa=1 ORDER BY codigo").fetchall()
    movimientos = []
    cuenta_info = None
    saldo_acumulado = 0.0

    if cuenta_id:
        cuenta_info = conn.execute("SELECT * FROM cuentas WHERE id = ?", (int(cuenta_id),)).fetchone()
        query = """
            SELECT c.numero, c.fecha, c.tipo, d.glosa, d.debe, d.haber
            FROM detalle_comprobante d
            JOIN comprobantes c ON d.comprobante_id = c.id
            WHERE d.cuenta_id = ? AND c.estado = 'aprobado'
        """
        params = [int(cuenta_id)]
        if fecha_desde:
            query += " AND c.fecha >= ?"
            params.append(fecha_desde)
        if fecha_hasta:
            query += " AND c.fecha <= ?"
            params.append(fecha_hasta)
        query += " ORDER BY c.fecha, c.id"
        rows = conn.execute(query, params).fetchall()
        for row in rows:
            if cuenta_info and cuenta_info['tipo'] in ('Activo', 'Gasto'):
                saldo_acumulado += row['debe'] - row['haber']
            else:
                saldo_acumulado += row['haber'] - row['debe']
            movimientos.append({
                'numero': row['numero'],
                'fecha': row['fecha'],
                'tipo': row['tipo'],
                'glosa': row['glosa'],
                'debe': row['debe'],
                'haber': row['haber'],
                'saldo': saldo_acumulado
            })

    return render_template('reportes/libro_mayor.html', cuentas=cuentas,
                           movimientos=movimientos, cuenta_info=cuenta_info,
                           cuenta_id=cuenta_id, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)


# ======================== ESTADOS FINANCIEROS ==============================
@app.route('/balance-general')
@login_required
def balance_general():
    fecha_hasta = request.args.get('fecha_hasta', date.today().isoformat()).strip()
    conn = db()

    def get_saldos(tipo):
        rows = conn.execute("""
            SELECT ct.id, ct.codigo, ct.nombre, ct.nivel,
                   COALESCE(SUM(d.debe),0) as total_debe,
                   COALESCE(SUM(d.haber),0) as total_haber
            FROM cuentas ct
            LEFT JOIN detalle_comprobante d ON ct.id = d.cuenta_id
            LEFT JOIN comprobantes c ON d.comprobante_id = c.id AND c.estado = 'aprobado' AND c.fecha <= ?
            WHERE ct.tipo = ? AND ct.activa = 1
            GROUP BY ct.id
            ORDER BY ct.codigo
        """, (fecha_hasta, tipo)).fetchall()
        result = []
        for r in rows:
            saldo = r['total_debe'] - r['total_haber']
            if tipo in ('Pasivo', 'Patrimonio'):
                saldo = r['total_haber'] - r['total_debe']
            if saldo != 0 or r['nivel'] <= 2:
                result.append({
                    'codigo': r['codigo'], 'nombre': r['nombre'],
                    'nivel': r['nivel'], 'saldo': saldo
                })
        return result

    activos = get_saldos('Activo')
    pasivos = get_saldos('Pasivo')
    patrimonio = get_saldos('Patrimonio')

    total_activos = sum(c['saldo'] for c in activos if c['nivel'] == 3)
    total_pasivos = sum(c['saldo'] for c in pasivos if c['nivel'] == 3)
    total_patrimonio = sum(c['saldo'] for c in patrimonio if c['nivel'] == 3)

    # Add net income to patrimonio
    ingresos = conn.execute("""
        SELECT COALESCE(SUM(d.haber) - SUM(d.debe), 0) as total
        FROM detalle_comprobante d
        JOIN comprobantes c ON d.comprobante_id = c.id
        JOIN cuentas ct ON d.cuenta_id = ct.id
        WHERE ct.tipo = 'Ingreso' AND c.estado = 'aprobado' AND c.fecha <= ?
    """, (fecha_hasta,)).fetchone()['total']

    gastos = conn.execute("""
        SELECT COALESCE(SUM(d.debe) - SUM(d.haber), 0) as total
        FROM detalle_comprobante d
        JOIN comprobantes c ON d.comprobante_id = c.id
        JOIN cuentas ct ON d.cuenta_id = ct.id
        WHERE ct.tipo = 'Gasto' AND c.estado = 'aprobado' AND c.fecha <= ?
    """, (fecha_hasta,)).fetchone()['total']

    resultado_neto = ingresos - gastos
    total_patrimonio += resultado_neto

    return render_template('reportes/balance_general.html',
                           activos=activos, pasivos=pasivos, patrimonio=patrimonio,
                           total_activos=total_activos, total_pasivos=total_pasivos,
                           total_patrimonio=total_patrimonio, resultado_neto=resultado_neto,
                           fecha_hasta=fecha_hasta)


@app.route('/estado-resultados')
@login_required
def estado_resultados():
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', date.today().isoformat()).strip()
    conn = db()

    def get_cuentas_tipo(tipo, naturaleza_debe=True):
        query = """
            SELECT ct.codigo, ct.nombre, ct.nivel,
                   COALESCE(SUM(d.debe),0) as total_debe,
                   COALESCE(SUM(d.haber),0) as total_haber
            FROM cuentas ct
            LEFT JOIN detalle_comprobante d ON ct.id = d.cuenta_id
            LEFT JOIN comprobantes c ON d.comprobante_id = c.id AND c.estado = 'aprobado'
        """
        params = []
        conditions = ["ct.tipo = ?", "ct.activa = 1"]
        params.append(tipo)
        if fecha_desde:
            conditions.append("(c.fecha >= ? OR c.fecha IS NULL)")
            params.append(fecha_desde)
        if fecha_hasta:
            conditions.append("(c.fecha <= ? OR c.fecha IS NULL)")
            params.append(fecha_hasta)
        query += " WHERE " + " AND ".join(conditions)
        query += " GROUP BY ct.id ORDER BY ct.codigo"
        rows = conn.execute(query, params).fetchall()
        result = []
        for r in rows:
            if naturaleza_debe:
                saldo = r['total_debe'] - r['total_haber']
            else:
                saldo = r['total_haber'] - r['total_debe']
            if saldo != 0 or r['nivel'] <= 2:
                result.append({
                    'codigo': r['codigo'], 'nombre': r['nombre'],
                    'nivel': r['nivel'], 'saldo': saldo
                })
        return result

    ingresos = get_cuentas_tipo('Ingreso', naturaleza_debe=False)
    gastos = get_cuentas_tipo('Gasto', naturaleza_debe=True)

    total_ingresos = sum(c['saldo'] for c in ingresos if c['nivel'] == 3)
    total_gastos = sum(c['saldo'] for c in gastos if c['nivel'] == 3)
    resultado = total_ingresos - total_gastos

    return render_template('reportes/estado_resultados.html',
                           ingresos=ingresos, gastos=gastos,
                           total_ingresos=total_ingresos, total_gastos=total_gastos,
                           resultado=resultado,
                           fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)


# ========================= USUARIOS ========================================
@app.route('/usuarios')
@admin_required
def usuarios_lista():
    usuarios = db().execute("SELECT * FROM usuarios ORDER BY id").fetchall()
    return render_template('usuarios/lista.html', usuarios=usuarios)


@app.route('/usuarios/crear', methods=['GET', 'POST'])
@admin_required
def usuarios_crear():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        nombre = request.form.get('nombre', '').strip()
        rol = request.form.get('rol', 'contador')

        if not username or not password or not nombre:
            flash('Todos los campos son obligatorios.', 'danger')
        elif rol not in ('admin', 'contador'):
            flash('Rol invalido.', 'danger')
        else:
            try:
                db().execute(
                    "INSERT INTO usuarios (username, password_hash, nombre, rol) VALUES (?,?,?,?)",
                    (username, generate_password_hash(password), nombre, rol)
                )
                db().commit()
                flash('Usuario creado exitosamente.', 'success')
                return redirect(url_for('usuarios_lista'))
            except sqlite3.IntegrityError:
                flash('El nombre de usuario ya existe.', 'danger')
    return render_template('usuarios/crear.html')


@app.route('/usuarios/editar/<int:user_id>', methods=['GET', 'POST'])
@admin_required
def usuarios_editar(user_id):
    conn = db()
    user = conn.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,)).fetchone()
    if not user:
        flash('Usuario no encontrado.', 'danger')
        return redirect(url_for('usuarios_lista'))

    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        rol = request.form.get('rol', 'contador')
        activo = 1 if request.form.get('activo') else 0
        password = request.form.get('password', '')

        if not nombre:
            flash('El nombre es obligatorio.', 'danger')
        else:
            if password:
                conn.execute(
                    "UPDATE usuarios SET nombre=?, rol=?, activo=?, password_hash=? WHERE id=?",
                    (nombre, rol, activo, generate_password_hash(password), user_id)
                )
            else:
                conn.execute(
                    "UPDATE usuarios SET nombre=?, rol=?, activo=? WHERE id=?",
                    (nombre, rol, activo, user_id)
                )
            conn.commit()
            flash('Usuario actualizado.', 'success')
            return redirect(url_for('usuarios_lista'))

    return render_template('usuarios/editar.html', user=user)


# ========================= TIPO DE CAMBIO ==================================
@app.route('/tipo-cambio', methods=['GET', 'POST'])
@login_required
def tipo_cambio():
    conn = db()
    if request.method == 'POST':
        fecha = request.form.get('fecha', '').strip()
        compra = request.form.get('compra', '').strip()
        venta = request.form.get('venta', '').strip()
        if fecha and compra and venta:
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO tipo_cambio (fecha, compra, venta) VALUES (?,?,?)",
                    (fecha, float(compra), float(venta))
                )
                conn.commit()
                flash('Tipo de cambio registrado.', 'success')
            except ValueError:
                flash('Valores invalidos.', 'danger')
    registros = conn.execute("SELECT * FROM tipo_cambio ORDER BY fecha DESC LIMIT 30").fetchall()
    return render_template('configuracion/tipo_cambio.html', registros=registros)


# ========================= UFV =============================================
@app.route('/ufv', methods=['GET', 'POST'])
@login_required
def ufv():
    conn = db()
    if request.method == 'POST':
        fecha = request.form.get('fecha', '').strip()
        valor = request.form.get('valor', '').strip()
        if fecha and valor:
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO ufv (fecha, valor) VALUES (?,?)",
                    (fecha, float(valor))
                )
                conn.commit()
                flash('UFV registrado.', 'success')
            except ValueError:
                flash('Valor invalido.', 'danger')
    registros = conn.execute("SELECT * FROM ufv ORDER BY fecha DESC LIMIT 30").fetchall()
    return render_template('configuracion/ufv.html', registros=registros)


# ========================= IMPORTAR EXCEL ==================================
@app.route('/importar', methods=['GET', 'POST'])
@login_required
def importar_excel():
    if request.method == 'POST':
        archivo = request.files.get('archivo')
        tipo_import = request.form.get('tipo_import', 'cuentas')
        if not archivo or not archivo.filename.endswith(('.xlsx', '.xls')):
            flash('Debe seleccionar un archivo Excel (.xlsx).', 'danger')
            return render_template('configuracion/importar.html')

        from utils.excel_import import importar_cuentas_excel, importar_comprobantes_excel
        try:
            if tipo_import == 'cuentas':
                count = importar_cuentas_excel(db(), archivo)
                flash(f'Se importaron {count} cuentas exitosamente.', 'success')
            elif tipo_import == 'comprobantes':
                count = importar_comprobantes_excel(db(), archivo, session['user_id'])
                flash(f'Se importaron {count} comprobantes exitosamente.', 'success')
        except Exception as e:
            flash(f'Error al importar: {str(e)}', 'danger')
    return render_template('configuracion/importar.html')


# ========================= EXPORTAR ========================================
@app.route('/exportar/libro-diario/excel')
@login_required
def exportar_libro_diario_excel():
    from utils.excel_export import exportar_libro_diario
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    conn = db()
    query = """
        SELECT c.numero, c.fecha, c.tipo, c.glosa as comp_glosa,
               d.glosa as det_glosa, d.debe, d.haber,
               ct.codigo as cuenta_codigo, ct.nombre as cuenta_nombre
        FROM comprobantes c
        JOIN detalle_comprobante d ON c.id = d.comprobante_id
        JOIN cuentas ct ON d.cuenta_id = ct.id
        WHERE c.estado = 'aprobado'
    """
    params = []
    if fecha_desde:
        query += " AND c.fecha >= ?"
        params.append(fecha_desde)
    if fecha_hasta:
        query += " AND c.fecha <= ?"
        params.append(fecha_hasta)
    query += " ORDER BY c.fecha, c.id, d.id"
    asientos = conn.execute(query, params).fetchall()
    buffer = exportar_libro_diario([dict(a) for a in asientos])
    return send_file(buffer, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     download_name='libro_diario.xlsx', as_attachment=True)


@app.route('/exportar/libro-mayor/excel')
@login_required
def exportar_libro_mayor_excel():
    from utils.excel_export import exportar_libro_mayor
    cuenta_id = request.args.get('cuenta_id', '').strip()
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    if not cuenta_id:
        flash('Seleccione una cuenta.', 'warning')
        return redirect(url_for('libro_mayor'))
    conn = db()
    cuenta_info = conn.execute("SELECT * FROM cuentas WHERE id = ?", (int(cuenta_id),)).fetchone()
    query = """
        SELECT c.numero, c.fecha, c.tipo, d.glosa, d.debe, d.haber
        FROM detalle_comprobante d
        JOIN comprobantes c ON d.comprobante_id = c.id
        WHERE d.cuenta_id = ? AND c.estado = 'aprobado'
    """
    params = [int(cuenta_id)]
    if fecha_desde:
        query += " AND c.fecha >= ?"
        params.append(fecha_desde)
    if fecha_hasta:
        query += " AND c.fecha <= ?"
        params.append(fecha_hasta)
    query += " ORDER BY c.fecha, c.id"
    rows = conn.execute(query, params).fetchall()

    saldo = 0.0
    movimientos = []
    for r in rows:
        if cuenta_info['tipo'] in ('Activo', 'Gasto'):
            saldo += r['debe'] - r['haber']
        else:
            saldo += r['haber'] - r['debe']
        movimientos.append({
            'numero': r['numero'], 'fecha': r['fecha'], 'tipo': r['tipo'],
            'glosa': r['glosa'], 'debe': r['debe'], 'haber': r['haber'], 'saldo': saldo
        })

    buffer = exportar_libro_mayor(dict(cuenta_info), movimientos)
    return send_file(buffer, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     download_name=f'libro_mayor_{cuenta_info["codigo"]}.xlsx', as_attachment=True)


@app.route('/exportar/libro-diario/pdf')
@login_required
def exportar_libro_diario_pdf():
    from utils.pdf_generator import generar_pdf_libro_diario
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    conn = db()
    query = """
        SELECT c.numero, c.fecha, c.tipo, c.glosa as comp_glosa,
               d.glosa as det_glosa, d.debe, d.haber,
               ct.codigo as cuenta_codigo, ct.nombre as cuenta_nombre
        FROM comprobantes c
        JOIN detalle_comprobante d ON c.id = d.comprobante_id
        JOIN cuentas ct ON d.cuenta_id = ct.id
        WHERE c.estado = 'aprobado'
    """
    params = []
    if fecha_desde:
        query += " AND c.fecha >= ?"
        params.append(fecha_desde)
    if fecha_hasta:
        query += " AND c.fecha <= ?"
        params.append(fecha_hasta)
    query += " ORDER BY c.fecha, c.id, d.id"
    asientos = conn.execute(query, params).fetchall()
    empresa = get_empresa()
    buffer = generar_pdf_libro_diario([dict(a) for a in asientos], empresa)
    return send_file(buffer, mimetype='application/pdf',
                     download_name='libro_diario.pdf', as_attachment=False)


@app.route('/exportar/balance-general/pdf')
@login_required
def exportar_balance_pdf():
    from utils.pdf_generator import generar_pdf_balance
    fecha_hasta = request.args.get('fecha_hasta', date.today().isoformat()).strip()
    conn = db()

    def get_saldos_pdf(tipo):
        rows = conn.execute("""
            SELECT ct.codigo, ct.nombre, ct.nivel,
                   COALESCE(SUM(d.debe),0) as total_debe,
                   COALESCE(SUM(d.haber),0) as total_haber
            FROM cuentas ct
            LEFT JOIN detalle_comprobante d ON ct.id = d.cuenta_id
            LEFT JOIN comprobantes c ON d.comprobante_id = c.id AND c.estado = 'aprobado' AND c.fecha <= ?
            WHERE ct.tipo = ? AND ct.activa = 1
            GROUP BY ct.id ORDER BY ct.codigo
        """, (fecha_hasta, tipo)).fetchall()
        result = []
        for r in rows:
            saldo = r['total_debe'] - r['total_haber']
            if tipo in ('Pasivo', 'Patrimonio'):
                saldo = r['total_haber'] - r['total_debe']
            if saldo != 0 or r['nivel'] <= 2:
                result.append({'codigo': r['codigo'], 'nombre': r['nombre'], 'nivel': r['nivel'], 'saldo': saldo})
        return result

    activos = get_saldos_pdf('Activo')
    pasivos = get_saldos_pdf('Pasivo')
    patrimonio = get_saldos_pdf('Patrimonio')
    empresa = get_empresa()
    buffer = generar_pdf_balance(activos, pasivos, patrimonio, empresa, fecha_hasta)
    return send_file(buffer, mimetype='application/pdf',
                     download_name='balance_general.pdf', as_attachment=False)


# ========================= EMPRESA =========================================
@app.route('/empresa', methods=['GET', 'POST'])
@admin_required
def empresa_config():
    conn = db()
    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        nit = request.form.get('nit', '').strip()
        direccion = request.form.get('direccion', '').strip()
        telefono = request.form.get('telefono', '').strip()
        conn.execute(
            "UPDATE empresa SET nombre=?, nit=?, direccion=?, telefono=? WHERE id=1",
            (nombre, nit, direccion, telefono)
        )
        conn.commit()
        flash('Datos de empresa actualizados.', 'success')
    empresa = conn.execute("SELECT * FROM empresa LIMIT 1").fetchone()
    return render_template('configuracion/empresa.html', empresa=empresa)


# ========================= API ENDPOINTS ===================================
@app.route('/api/cuentas')
@login_required
def api_cuentas():
    cuentas = db().execute(
        "SELECT id, codigo, nombre, tipo, nivel FROM cuentas WHERE activa=1 ORDER BY codigo"
    ).fetchall()
    return jsonify([dict(c) for c in cuentas])


# ============================= MAIN ========================================
if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
