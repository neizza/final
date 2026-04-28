import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, 'contabilidad.db')
SECRET_KEY = os.environ.get('SECRET_KEY', 'clave-secreta-cambiar-en-produccion')
EMPRESA_NOMBRE = 'Mi Empresa S.R.L.'
EMPRESA_NIT = '1234567890'
EMPRESA_DIRECCION = 'Av. Principal #123'
EMPRESA_TELEFONO = '+591 70000000'
MONEDA = 'BOB'
