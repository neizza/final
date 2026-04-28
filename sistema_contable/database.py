import sqlite3
from config import DATABASE
from werkzeug.security import generate_password_hash


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            nombre TEXT NOT NULL,
            rol TEXT NOT NULL DEFAULT 'contador',
            activo INTEGER DEFAULT 1,
            fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS empresa (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            nit TEXT,
            direccion TEXT,
            telefono TEXT,
            moneda TEXT DEFAULT 'BOB'
        );

        CREATE TABLE IF NOT EXISTS cuentas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT UNIQUE NOT NULL,
            nombre TEXT NOT NULL,
            tipo TEXT NOT NULL,
            nivel INTEGER NOT NULL,
            cuenta_padre_id INTEGER,
            glosa TEXT,
            activa INTEGER DEFAULT 1,
            fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (cuenta_padre_id) REFERENCES cuentas(id)
        );

        CREATE TABLE IF NOT EXISTS comprobantes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT UNIQUE NOT NULL,
            fecha DATE NOT NULL,
            tipo TEXT NOT NULL,
            glosa TEXT,
            total_debe REAL DEFAULT 0,
            total_haber REAL DEFAULT 0,
            estado TEXT DEFAULT 'borrador',
            usuario_id INTEGER,
            fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        );

        CREATE TABLE IF NOT EXISTS detalle_comprobante (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            comprobante_id INTEGER NOT NULL,
            cuenta_id INTEGER NOT NULL,
            glosa TEXT,
            debe REAL DEFAULT 0,
            haber REAL DEFAULT 0,
            FOREIGN KEY (comprobante_id) REFERENCES comprobantes(id) ON DELETE CASCADE,
            FOREIGN KEY (cuenta_id) REFERENCES cuentas(id)
        );

        CREATE TABLE IF NOT EXISTS tipo_cambio (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha DATE UNIQUE NOT NULL,
            compra REAL NOT NULL,
            venta REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ufv (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha DATE UNIQUE NOT NULL,
            valor REAL NOT NULL
        );
    ''')

    # Create default admin user if not exists
    existing = cursor.execute("SELECT id FROM usuarios WHERE username = 'admin'").fetchone()
    if not existing:
        cursor.execute(
            "INSERT INTO usuarios (username, password_hash, nombre, rol) VALUES (?, ?, ?, ?)",
            ('admin', generate_password_hash('admin123'), 'Administrador', 'admin')
        )

    # Create default empresa if not exists
    existing = cursor.execute("SELECT id FROM empresa LIMIT 1").fetchone()
    if not existing:
        cursor.execute(
            "INSERT INTO empresa (nombre, nit, direccion, telefono) VALUES (?, ?, ?, ?)",
            ('Mi Empresa S.R.L.', '1234567890', 'Av. Principal #123', '+591 70000000')
        )

    # Create default chart of accounts (Plan de cuentas boliviano)
    existing = cursor.execute("SELECT id FROM cuentas LIMIT 1").fetchone()
    if not existing:
        cuentas_default = [
            # Nivel 1 - Grupos
            ('1', 'Activo', 'Activo', 1, None, 'Bienes y derechos de la empresa'),
            ('2', 'Pasivo', 'Pasivo', 1, None, 'Obligaciones de la empresa'),
            ('3', 'Patrimonio', 'Patrimonio', 1, None, 'Capital y reservas'),
            ('4', 'Ingresos', 'Ingreso', 1, None, 'Ingresos operativos y no operativos'),
            ('5', 'Gastos', 'Gasto', 1, None, 'Gastos operativos y no operativos'),
            # Nivel 2 - Subgrupos
            ('11', 'Activo Corriente', 'Activo', 2, None, 'Activos a corto plazo'),
            ('12', 'Activo No Corriente', 'Activo', 2, None, 'Activos a largo plazo'),
            ('21', 'Pasivo Corriente', 'Pasivo', 2, None, 'Obligaciones a corto plazo'),
            ('22', 'Pasivo No Corriente', 'Pasivo', 2, None, 'Obligaciones a largo plazo'),
            ('31', 'Capital', 'Patrimonio', 2, None, 'Capital social'),
            ('32', 'Reservas', 'Patrimonio', 2, None, 'Reservas legales y estatutarias'),
            ('41', 'Ingresos Operativos', 'Ingreso', 2, None, 'Ingresos por actividad principal'),
            ('42', 'Otros Ingresos', 'Ingreso', 2, None, 'Ingresos no operativos'),
            ('51', 'Gastos Operativos', 'Gasto', 2, None, 'Gastos de operacion'),
            ('52', 'Gastos Administrativos', 'Gasto', 2, None, 'Gastos de administracion'),
            # Nivel 3 - Cuentas
            ('1101', 'Caja', 'Activo', 3, None, 'Efectivo en caja'),
            ('1102', 'Bancos', 'Activo', 3, None, 'Depositos en bancos'),
            ('1103', 'Cuentas por Cobrar', 'Activo', 3, None, 'Creditos a clientes'),
            ('1104', 'Inventarios', 'Activo', 3, None, 'Mercaderias y suministros'),
            ('1201', 'Terrenos', 'Activo', 3, None, 'Terrenos de propiedad'),
            ('1202', 'Edificios', 'Activo', 3, None, 'Edificios y construcciones'),
            ('1203', 'Muebles y Enseres', 'Activo', 3, None, 'Mobiliario de oficina'),
            ('1204', 'Vehiculos', 'Activo', 3, None, 'Vehiculos de la empresa'),
            ('1205', 'Equipo de Computacion', 'Activo', 3, None, 'Equipos informaticos'),
            ('1206', 'Depreciacion Acumulada', 'Activo', 3, None, 'Depreciacion acumulada de activos fijos'),
            ('2101', 'Cuentas por Pagar', 'Pasivo', 3, None, 'Deudas a proveedores'),
            ('2102', 'Sueldos por Pagar', 'Pasivo', 3, None, 'Sueldos pendientes'),
            ('2103', 'Impuestos por Pagar', 'Pasivo', 3, None, 'Obligaciones tributarias'),
            ('2104', 'Aportes por Pagar', 'Pasivo', 3, None, 'Aportes laborales pendientes'),
            ('2201', 'Prestamos Bancarios LP', 'Pasivo', 3, None, 'Prestamos a largo plazo'),
            ('3101', 'Capital Social', 'Patrimonio', 3, None, 'Aporte de socios'),
            ('3102', 'Resultados Acumulados', 'Patrimonio', 3, None, 'Utilidades o perdidas acumuladas'),
            ('3201', 'Reserva Legal', 'Patrimonio', 3, None, 'Reserva legal obligatoria'),
            ('4101', 'Ventas', 'Ingreso', 3, None, 'Ingresos por ventas'),
            ('4102', 'Servicios Prestados', 'Ingreso', 3, None, 'Ingresos por servicios'),
            ('4201', 'Ingresos Financieros', 'Ingreso', 3, None, 'Intereses ganados'),
            ('4202', 'Otros Ingresos', 'Ingreso', 3, None, 'Ingresos extraordinarios'),
            ('5101', 'Costo de Ventas', 'Gasto', 3, None, 'Costo de mercaderia vendida'),
            ('5102', 'Gastos de Personal', 'Gasto', 3, None, 'Sueldos y salarios'),
            ('5103', 'Servicios Basicos', 'Gasto', 3, None, 'Agua, luz, telefono'),
            ('5104', 'Alquileres', 'Gasto', 3, None, 'Alquiler de oficinas'),
            ('5201', 'Depreciaciones', 'Gasto', 3, None, 'Gasto por depreciacion'),
            ('5202', 'Gastos Financieros', 'Gasto', 3, None, 'Intereses pagados'),
            ('5203', 'Impuestos', 'Gasto', 3, None, 'IT, IUE, etc.'),
            # Nivel 4 - Subcuentas
            ('110101', 'Caja General', 'Activo', 4, None, 'Caja principal'),
            ('110102', 'Caja Chica', 'Activo', 4, None, 'Fondo fijo de caja chica'),
            ('110201', 'Banco Nacional de Bolivia', 'Activo', 4, None, 'Cuenta BNB'),
            ('110202', 'Banco Mercantil Santa Cruz', 'Activo', 4, None, 'Cuenta BMSC'),
            # Nivel 5 - Auxiliares
            ('1101010001', 'Caja Moneda Nacional', 'Activo', 5, None, 'Efectivo en bolivianos'),
            ('1101010002', 'Caja Moneda Extranjera', 'Activo', 5, None, 'Efectivo en dolares'),
            ('1101020001', 'Caja Chica Oficina Central', 'Activo', 5, None, 'Caja chica sede principal'),
        ]
        for c in cuentas_default:
            cursor.execute(
                "INSERT INTO cuentas (codigo, nombre, tipo, nivel, cuenta_padre_id, glosa) VALUES (?, ?, ?, ?, ?, ?)",
                c
            )
        # Update parent references based on code hierarchy
        _update_parent_references(cursor)

    conn.commit()
    conn.close()


def _update_parent_references(cursor):
    """Automatically set cuenta_padre_id based on code hierarchy."""
    cuentas = cursor.execute("SELECT id, codigo, nivel FROM cuentas ORDER BY nivel, codigo").fetchall()
    for cuenta in cuentas:
        if cuenta['nivel'] == 1:
            continue
        codigo = cuenta['codigo']
        # Find parent by matching the prefix
        parent_code = _get_parent_code(codigo, cuenta['nivel'])
        if parent_code:
            parent = cursor.execute(
                "SELECT id FROM cuentas WHERE codigo = ?", (parent_code,)
            ).fetchone()
            if parent:
                cursor.execute(
                    "UPDATE cuentas SET cuenta_padre_id = ? WHERE id = ?",
                    (parent['id'], cuenta['id'])
                )


def _get_parent_code(codigo, nivel):
    """Get parent code based on the coding structure."""
    length_map = {1: 0, 2: 1, 3: 2, 4: 4, 5: 6}
    parent_len = length_map.get(nivel)
    if parent_len and parent_len > 0:
        return codigo[:parent_len]
    return None
