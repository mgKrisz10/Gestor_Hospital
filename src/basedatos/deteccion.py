"""Dónde está SQL Server: la cadena de conexión.

La cadena de conexión se busca en este orden:

1. La que se pase como argumento (las pruebas lo hacen).
2. La variable de entorno HOSPITAL_SQLSERVER_CONNECTION_STRING.
3. La primera línea útil de sqlserver/conexion.txt.
4. Si no hay ninguna, se busca SQL Server en esta computadora (instancias que
   Windows tiene registradas, localhost\\SQLEXPRESS, localhost y LocalDB) con la
   cuenta de Windows, se crea la base GestorHospital si falta y la cadena
   encontrada se guarda en sqlserver/conexion.txt para el próximo inicio.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VARIABLE_CONEXION = 'HOSPITAL_SQLSERVER_CONNECTION_STRING'
ARCHIVO_CONEXION = ROOT / 'sqlserver' / 'conexion.txt'
BASE_PREDETERMINADA = 'GestorHospital'
DRIVERS_ODBC = ('ODBC Driver 18 for SQL Server', 'ODBC Driver 17 for SQL Server')
# Instancias que se prueban si el registro de Windows no lista ninguna.
SERVIDORES_COMUNES = ('localhost\\SQLEXPRESS', 'localhost', '(localdb)\\MSSQLLocalDB')
CLAVE_INSTANCIAS = r'SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL'
ESPERA_DETECCION_S = 5
# Se recuerda la instancia encontrada para no buscarla otra vez: (driver, servidor).
_servidor_detectado: tuple[str, str] | None = None


class SinSqlServer(RuntimeError):
    """En esta computadora falta SQL Server, el ODBC Driver o pyodbc."""


def _leer_cadena(archivo: Path) -> str:
    if not archivo.is_file():
        return ''
    lineas = [l.strip() for l in archivo.read_text(encoding='utf-8-sig').splitlines()]
    return next((l for l in lineas if l and not l.startswith('#')), '')


def cadena_conexion(valor: str | None = None) -> str:
    """Cadena ODBC: argumento, variable de entorno, ``sqlserver/conexion.txt``
    o, si no hay ninguna, la instancia local de SQL Server que se detecte."""
    if valor:
        return str(valor).strip()
    texto = os.environ.get(VARIABLE_CONEXION, '').strip() or _leer_cadena(ARCHIVO_CONEXION)
    if texto:
        return texto
    texto = detectar_conexion()
    _guardar_conexion(texto)
    return texto


def cadena_para(driver: str, servidor: str, base: str) -> str:
    """Cadena para una instancia local con el usuario de Windows."""
    return (f'DRIVER={{{driver}}};SERVER={servidor};DATABASE={base};'
            'Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;')


def servidores_locales() -> list[str]:
    """Instancias de SQL Server instaladas según el registro de Windows,
    seguidas de las ubicaciones habituales, sin repetir."""
    candidatos = []
    try:
        import winreg
    except ImportError:
        winreg = None
    if winreg is not None:
        for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                clave = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLAVE_INSTANCIAS, 0,
                                       winreg.KEY_READ | vista)
            except OSError:
                continue
            with clave:
                i = 0
                while True:
                    try:
                        nombre = winreg.EnumValue(clave, i)[0]
                    except OSError:
                        break
                    candidatos.append('localhost' if nombre.upper() == 'MSSQLSERVER'
                                      else f'localhost\\{nombre}')
                    i += 1
    candidatos.extend(SERVIDORES_COMUNES)
    vistos, unicos = set(), []
    for servidor in candidatos:
        if servidor.lower() not in vistos:
            vistos.add(servidor.lower())
            unicos.append(servidor)
    return unicos


def _pyodbc():
    try:
        import pyodbc
    except ImportError as exc:
        raise SinSqlServer('Falta el paquete pyodbc. Abre INICIAR.bat (lo instala solo) '
                           'o ejecuta: python -m pip install -r requirements.txt') from exc
    return pyodbc


def _crear_base_si_falta(raw, base: str):
    raw.execute("DECLARE @n sysname = ?; IF DB_ID(@n) IS NULL BEGIN "
                "DECLARE @s nvarchar(400) = N'CREATE DATABASE ' + QUOTENAME(@n); EXEC(@s); END", base)


def detectar_conexion(base: str = BASE_PREDETERMINADA) -> str:
    """Busca una instancia local de SQL Server, crea ``base`` si no existe y
    devuelve la cadena de conexión. Falla con :class:`SinSqlServer`."""
    global _servidor_detectado
    pyodbc = _pyodbc()
    if _servidor_detectado is None:
        instalados = set(pyodbc.drivers())
        driver = next((d for d in DRIVERS_ODBC if d in instalados), None)
        if driver is None:
            raise SinSqlServer('Falta Microsoft ODBC Driver 18 for SQL Server. '
                               'Ejecuta INSTALAR_SQLSERVER.bat para instalarlo.')
        probados = []
        for servidor in servidores_locales():
            try:
                raw = pyodbc.connect(cadena_para(driver, servidor, 'master'), autocommit=True,
                                     timeout=ESPERA_DETECCION_S)
            except pyodbc.Error:
                probados.append(servidor)
                continue
            raw.close()
            _servidor_detectado = (driver, servidor)
            break
        else:
            raise SinSqlServer('No se encontró SQL Server en esta computadora (se probó: '
                               + ', '.join(probados) + '). Ejecuta INSTALAR_SQLSERVER.bat; si ya '
                               'está instalado, revisa que su servicio esté iniciado o indica la '
                               f'conexión en sqlserver/conexion.txt o en {VARIABLE_CONEXION}.')
    driver, servidor = _servidor_detectado
    raw = pyodbc.connect(cadena_para(driver, servidor, 'master'), autocommit=True,
                         timeout=ESPERA_DETECCION_S)
    try:
        _crear_base_si_falta(raw, base)
    finally:
        raw.close()
    return cadena_para(driver, servidor, base)


def _guardar_conexion(texto: str):
    """Guarda la conexión detectada para que el próximo inicio sea inmediato."""
    try:
        ARCHIVO_CONEXION.write_text('# Generado automáticamente al iniciar. Bórralo para volver a '
                                    'detectar SQL Server.\n' + texto + '\n', encoding='utf-8')
    except OSError:
        pass


def _con_base(cadena: str, base: str) -> str:
    """La misma cadena apuntando a otra base de datos."""
    if re.search(r'(?i)(^|;)\s*(DATABASE|Initial Catalog)\s*=', cadena):
        return re.sub(r'(?i)((?:^|;)\s*(?:DATABASE|Initial Catalog)\s*=)[^;]*', r'\g<1>' + base, cadena)
    return cadena.rstrip(';') + f';DATABASE={base};'


def _base_de(cadena: str) -> str | None:
    m = re.search(r'(?i)(?:^|;)\s*(?:DATABASE|Initial Catalog)\s*=\s*([^;]*)', cadena)
    nombre = m.group(1).strip().strip('{}[]') if m else ''
    return nombre or None
