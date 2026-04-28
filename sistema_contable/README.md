# Sistema Contable Completo

Sistema contable profesional desarrollado en Python con Flask.

## Caracteristicas

1. **Plan de Cuentas** - Codificacion de 10 digitos con 5 niveles jerarquicos
2. **Comprobantes Contables** - Ingreso, Egreso y Diario con validacion Debe = Haber
3. **Libro Diario** - Registro cronologico de todos los asientos
4. **Libro Mayor** - Movimientos por cuenta con saldo acumulado
5. **Balance General** - Estado de situacion financiera
6. **Estado de Resultados** - Ingresos vs Gastos con resultado del ejercicio
7. **Usuarios y Seguridad** - Login, roles (admin/contador), control de acceso
8. **Reportes** - Exportar a PDF y Excel
9. **Tipo de Cambio y UFV** - Registro de valores diarios
10. **Importar desde Excel** - Cuentas y comprobantes

## Estructura de Codificacion (10 digitos)

```
Nivel 1 → 1 digito   → Grupo        (Ej: 1 = Activo)
Nivel 2 → 2 digitos  → Subgrupo     (Ej: 11 = Activo Corriente)
Nivel 3 → 4 digitos  → Cuenta       (Ej: 1101 = Caja)
Nivel 4 → 6 digitos  → Subcuenta    (Ej: 110101 = Caja General)
Nivel 5 → 10 digitos → Auxiliar     (Ej: 1101010001 = Caja Moneda Nacional)
```

## Instalacion

```bash
# Instalar dependencias
pip install -r requirements.txt

# Ejecutar
python app.py
```

## Acceso

- URL: http://localhost:5000
- Usuario: `admin`
- Contrasena: `admin123`

## Dependencias

- **Flask** - Framework web
- **ReportLab** - Generacion de PDF
- **openpyxl** - Exportar/Importar Excel
- **SQLite** - Base de datos (incluida en Python)

## Base de Datos

Tablas principales:
- `usuarios` - Gestion de usuarios y roles
- `cuentas` - Plan de cuentas con jerarquia
- `comprobantes` - Comprobantes contables
- `detalle_comprobante` - Lineas de detalle
- `tipo_cambio` - Historial de tipo de cambio
- `ufv` - Historial de UFV
- `empresa` - Datos de la empresa
