"""Lo que comparten todos los servicios: la conexión, la fecha de hoy y los datos iniciales."""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import basedatos
from .. import validaciones as validar
from ..especialidades import ESPECIALIDADES_HOSPITAL, normalizar

ARCHIVO_MEDICOS = basedatos.ROOT / 'data' / 'medicos_iniciales.json'
# Ciudad de México no usa horario de verano desde 2022: siempre UTC-06:00.
# No se usa ZoneInfo porque en Windows Python puede no traer la base de zonas horarias.
ZONA_HOSPITAL = timezone(timedelta(hours=-6))


class ServicioBase:
    def __init__(self, cadena_conexion: str | None = None, archivo_medicos: str | Path | None = None):
        self.cadena_conexion = basedatos.cadena_conexion(cadena_conexion)
        self.archivo_medicos = Path(archivo_medicos or ARCHIVO_MEDICOS)
        basedatos.preparar_esquema(self.cadena_conexion)
        self._cargar_datos_iniciales()

    @contextmanager
    def _conexion(self):
        con = basedatos.conectar(self.cadena_conexion)
        try:
            yield con
        finally:
            con.close()

    # --- Fecha y hora del hospital ---------------------------------------------------

    @staticmethod
    def ahora() -> datetime:
        return datetime.now(ZONA_HOSPITAL)

    @classmethod
    def hoy(cls):
        return cls.ahora().date()

    def _exigir_no_pasado(self, fecha: str, inicio: int | None = None) -> None:
        validar.no_es_pasado(fecha, inicio, self.ahora())

    # --- Datos iniciales ----------------------------------------------------------------

    def _cargar_datos_iniciales(self) -> None:
        """Agrega lo que falte sin borrar nada; se puede ejecutar en cada inicio."""
        medicos = json.loads(self.archivo_medicos.read_text(encoding='utf-8'))['doctores']
        with self._conexion() as con, con.transaccion():
            # 1. Médicos de demostración.
            for m in medicos:
                con.execute('''INSERT INTO doctores(id,nombre,especialidad) SELECT ?,?,?
                    WHERE NOT EXISTS (SELECT 1 FROM doctores WHERE id=?)''',
                            (m['id'], m['nombre'], m['especialidad'], m['id']))

            # 2. Catálogo de especialidades del hospital.
            for especialidad in ESPECIALIDADES_HOSPITAL:
                con.execute('''INSERT INTO especialidades_hospital(nombre) SELECT ?
                    WHERE NOT EXISTS (SELECT 1 FROM especialidades_hospital WHERE nombre=?)''',
                            (especialidad, especialidad))

            # 3. Cada médico tiene al menos su especialidad principal en doctor_especialidades.
            for d in con.execute('SELECT id,especialidad FROM doctores').fetchall():
                especialidad = normalizar(d['especialidad']) or d['especialidad']
                con.execute('''INSERT INTO doctor_especialidades(doctor_id,especialidad) SELECT ?,?
                    WHERE NOT EXISTS (SELECT 1 FROM doctor_especialidades
                                      WHERE doctor_id=? AND especialidad=?)''',
                            (d['id'], especialidad, d['id'], especialidad))
