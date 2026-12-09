"""Base de datos de pruebas en SQL Server.

Las pruebas que guardan datos necesitan una base de SQL Server dedicada a
pruebas, indicada en HOSPITAL_SQLSERVER_TEST_CONNECTION_STRING o en
sqlserver/conexion_pruebas.txt. Si no se indica, se usa la instancia local
que se detecte y la base GestorHospital_Pruebas, que se crea si falta. Su
nombre debe contener "prueba" o "test", porque cada prueba borra y recrea
todas las tablas. Sin SQL Server disponible, esas pruebas se omiten.
"""
import os
import unittest

from src import basedatos

VARIABLE = 'HOSPITAL_SQLSERVER_TEST_CONNECTION_STRING'
ARCHIVO = basedatos.ROOT / 'sqlserver' / 'conexion_pruebas.txt'
# Orden inverso a las claves foráneas. Se incluyen 'notificaciones' y 'ausencias', de
# versiones anteriores, para limpiar bases de prueba que todavía las tengan.
TABLAS = ('notificaciones', 'suspensiones_doctor', 'ausencias', 'usuarios', 'citas',
          'doctor_especialidades', 'especialidades_hospital', 'pacientes', 'doctores')


BASE_PRUEBAS = 'GestorHospital_Pruebas'


def cadena_prueba():
    cadena = os.environ.get(VARIABLE, '').strip() or basedatos._leer_cadena(ARCHIVO)
    if cadena:
        return cadena
    # Sin configuración, usar el SQL Server local y crear la base de pruebas.
    try:
        return basedatos.detectar_conexion(BASE_PRUEBAS)
    except basedatos.SinSqlServer as exc:
        raise unittest.SkipTest(f'Sin SQL Server para pruebas ({exc}). Define {VARIABLE} '
                                'o crea sqlserver/conexion_pruebas.txt') from exc


def base_de_prueba():
    """Devuelve la cadena de conexión de la base de pruebas, sin tablas."""
    cadena = cadena_prueba()
    nombre = (basedatos._base_de(cadena) or '').lower()
    if 'prueba' in nombre or 'test' in nombre:
        basedatos.crear_base_si_falta(cadena)
    with basedatos.conectar(cadena) as con:
        nombre = str(con.execute('SELECT DB_NAME() AS nombre').fetchone()[0] or '')
        if 'prueba' not in nombre.lower() and 'test' not in nombre.lower():
            raise RuntimeError(f'La base "{nombre}" no parece de pruebas; las pruebas borran todas '
                               'sus tablas. Usa una base cuyo nombre contenga "prueba" o "test".')
        for tabla in TABLAS:
            con.execute(f'DROP TABLE IF EXISTS dbo.{tabla}')
    return cadena


def leer_cita(hospital, cita_id):
    """La cita con ese folio tal como aparece en la agenda (estado, fecha, médico...)."""
    return next(c for c in hospital.listar_citas() if c['id'] == cita_id)
