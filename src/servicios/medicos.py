"""Médicos: catálogo, alta, baja y reactivación."""
from __future__ import annotations

from .. import basedatos
from ..errores import ReglaNegocioError
from ..especialidades import ESPECIALIDADES_HOSPITAL, normalizar
from . import consultas as q


class Medicos:
    # --- Consultas ------------------------------------------------------------------------

    def listar_doctores(self):
        """Médicos activos, para elegir con quién agendar."""
        with self._conexion() as con:
            filas = con.execute('SELECT id,nombre,especialidad FROM doctores '
                                'WHERE activo=1 ORDER BY id').fetchall()
            return [dict(f, especialidades=q.especialidades_de(con, f['id'])) for f in filas]

    def listar_doctores_todos(self):
        """Todos los médicos, también los dados de baja (pantalla de administración)."""
        with self._conexion() as con:
            filas = con.execute('''SELECT d.id,d.nombre,d.especialidad,d.activo,
                    (SELECT COUNT(*) FROM citas c WHERE c.doctor_id=d.id
                        AND c.estado='programada') AS citas_programadas
                FROM doctores d ORDER BY d.id''').fetchall()
            return [dict(f, especialidades=q.especialidades_de(con, f['id'])) for f in filas]

    def directorio_medicos(self):
        """Directorio para recepción y administración: sin datos de pacientes."""
        with self._conexion() as con:
            filas = con.execute('''SELECT d.id,d.nombre,d.especialidad,d.activo,
                    (SELECT COUNT(*) FROM citas c WHERE c.doctor_id=d.id
                        AND c.estado='programada') AS citas_programadas,
                    (SELECT COUNT(*) FROM citas c WHERE c.doctor_id=d.id
                        AND c.estado='pendiente_reagendar') AS citas_por_reagendar
                FROM doctores d ORDER BY d.nombre''').fetchall()
            return [dict(f, especialidades=q.especialidades_de(con, f['id'])) for f in filas]

    def listar_especialidades(self):
        with self._conexion() as con:
            return [f['nombre'] for f in con.execute(
                'SELECT nombre FROM especialidades_hospital ORDER BY nombre')]

    def doctor_activo(self, doctor_id) -> bool:
        with self._conexion() as con:
            fila = con.execute('SELECT activo FROM doctores WHERE id=?', (doctor_id,)).fetchone()
            return bool(fila and fila['activo'])

    def impacto_doctor(self, doctor_id):
        """Cuántas citas tiene el médico, para avisar antes de darlo de baja."""
        with self._conexion() as con:
            doctor = con.execute('SELECT id,nombre,especialidad,activo FROM doctores WHERE id=?',
                                 (doctor_id,)).fetchone()
            if doctor is None:
                raise ReglaNegocioError('Doctor no encontrado')
            conteo = con.execute('''SELECT COUNT(*) total,
                    COALESCE(SUM(CASE WHEN estado='programada' AND fecha>=? THEN 1 ELSE 0 END),0) futuras
                FROM citas WHERE doctor_id=?''', (self.hoy().isoformat(), doctor_id)).fetchone()
        return {'ok': True, 'doctor': dict(doctor), 'citas_historicas': conteo['total'],
                'citas_por_reagendar': conteo['futuras']}

    # --- Alta -------------------------------------------------------------------------------

    def registrar_doctor(self, doctor_id, nombre, especialidad=None, especialidades=None):
        """Da de alta un médico con una o varias especialidades del catálogo del hospital.

        La primera especialidad de la lista es la principal.
        """
        doctor_id = str(doctor_id or '').strip().upper()
        nombre = str(nombre or '').strip()
        elegidas = self._especialidades_validas(
            especialidades if especialidades is not None else [especialidad])
        if not (3 <= len(doctor_id) <= 12) or not doctor_id.isalnum():
            raise ReglaNegocioError('ID del médico: 3-12 letras o números')
        if not (3 <= len(nombre) <= 120):
            raise ReglaNegocioError('Nombre del médico: 3-120 caracteres')
        try:
            with self._conexion() as con, con.transaccion():
                catalogo = {f['nombre'] for f in con.execute('SELECT nombre FROM especialidades_hospital')}
                if not set(elegidas) <= catalogo:
                    raise ReglaNegocioError('El hospital no ofrece todas las especialidades solicitadas')
                con.execute('INSERT INTO doctores(id,nombre,especialidad) VALUES (?,?,?)',
                            (doctor_id, nombre, elegidas[0]))
                con.executemany('INSERT INTO doctor_especialidades(doctor_id,especialidad) VALUES (?,?)',
                                [(doctor_id, e) for e in elegidas])
        except basedatos.ErrorIntegridad as exc:
            raise ReglaNegocioError('Ya existe un médico con ese ID') from exc
        return {'ok': True, 'doctor': {'id': doctor_id, 'nombre': nombre,
                                       'especialidad': elegidas[0], 'especialidades': elegidas}}

    @staticmethod
    def _especialidades_validas(valores) -> list[str]:
        """Escribe cada especialidad como en el catálogo ('cardiologia' -> 'Cardiología')."""
        if not isinstance(valores, list) or not valores or len(valores) > len(ESPECIALIDADES_HOSPITAL):
            raise ReglaNegocioError('Selecciona una o más especialidades del hospital')
        elegidas = []
        for valor in valores:
            nombre = normalizar(valor)
            if nombre is None:
                raise ReglaNegocioError(f'Especialidad no autorizada por el hospital: {valor}')
            if nombre in elegidas:
                raise ReglaNegocioError('No repitas especialidades para el mismo médico')
            elegidas.append(nombre)
        return elegidas

    # --- Baja y reactivación --------------------------------------------------------------

    def dar_baja_doctor(self, doctor_id):
        """El médico deja de atender. Nada se borra:

        - Sus citas futuras quedan 'pendiente_reagendar' (recepción las reasigna).
        - Sus cuentas activas se desactivan y se anotan en suspensiones_doctor,
          para reactivar después solo esas cuentas.
        """
        hoy = self.hoy().isoformat()
        with self._conexion() as con, con.transaccion():
            q.exigir_doctor_activo(con, doctor_id)
            futuras = con.execute('''SELECT id FROM citas
                WHERE doctor_id=? AND estado='programada' AND fecha>=?''', (doctor_id, hoy)).fetchall()
            con.execute("""UPDATE citas SET estado='pendiente_reagendar',
                                            cancelacion_motivo=N'Baja del médico'
                WHERE doctor_id=? AND estado='programada' AND fecha>=?""", (doctor_id, hoy))
            con.execute('UPDATE doctores SET activo=0 WHERE id=?', (doctor_id,))
            con.execute('''INSERT INTO suspensiones_doctor(doctor_id,usuario_id)
                SELECT ?,u.id FROM usuarios u WHERE u.doctor_id=? AND u.activo=1
                AND NOT EXISTS (SELECT 1 FROM suspensiones_doctor s
                                WHERE s.doctor_id=? AND s.usuario_id=u.id)''',
                        (doctor_id, doctor_id, doctor_id))
            con.execute('UPDATE usuarios SET activo=0 WHERE doctor_id=?', (doctor_id,))
        return {'ok': True, 'doctor_id': doctor_id, 'pendientes_reagendar': [c['id'] for c in futuras],
                'citas_conservadas': True}

    def reactivar_doctor(self, doctor_id):
        """Vuelve a activar al médico y las cuentas que se suspendieron con su baja.

        Las citas pendientes de reagendar no cambian: hay que reasignarlas una por una.
        """
        with self._conexion() as con, con.transaccion():
            fila = con.execute('SELECT activo FROM doctores WHERE id=?', (doctor_id,)).fetchone()
            if fila is None:
                raise ReglaNegocioError('Doctor no encontrado')
            if fila['activo']:
                raise ReglaNegocioError('El médico ya está activo')
            con.execute('UPDATE doctores SET activo=1 WHERE id=?', (doctor_id,))
            con.execute('''UPDATE usuarios SET activo=1 WHERE id IN
                (SELECT usuario_id FROM suspensiones_doctor WHERE doctor_id=?)''', (doctor_id,))
            con.execute('DELETE FROM suspensiones_doctor WHERE doctor_id=?', (doctor_id,))
        return {'ok': True, 'doctor_id': doctor_id, 'activo': True}
