"""Acceso a Microsoft SQL Server (con pyodbc y ODBC Driver 18).

- deteccion.py: encuentra SQL Server y arma la cadena de conexión.
- conexion.py:  abre conexiones, ejecuta consultas y maneja transacciones.

El resto del programa solo usa los nombres importados aquí, por ejemplo
``basedatos.conectar(...)``.
"""
from .conexion import (ESQUEMA, Conexion, ErrorIntegridad, Fila, Resultado, conectar,
                       crear_base_si_falta, lotes_esquema, preparar_esquema)
from .deteccion import (ARCHIVO_CONEXION, ROOT, VARIABLE_CONEXION, SinSqlServer, _base_de,
                        _con_base, _leer_cadena, cadena_conexion, cadena_para,
                        detectar_conexion, servidores_locales)
