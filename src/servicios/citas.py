"""Citas: horarios libres, agendar, cancelar, reprogramar y consultar."""
from __future__ import annotations

from datetime import date

from .. import validaciones as validar
from ..errores import ReglaNegocioError
from ..especialidades import normalizar
from ..horarios import HORARIO_LABORAL, Error, buscar_disponibilidad
from . import consultas as q


class Citas:
    # --- Horarios libres ---------------------------------------------------------------------

    def disponibilidad(self, doctor_id, fecha, duracion):
        """Espacios libres del médico ese día, con la duración pedida."""
        fecha = validar.fecha(fecha)
        with self._conexion() as con:
            q.exigir_doctor_activo(con, doctor_id)
            duracion = validar.entero(duracion, 'Duración')
            validar.horario(HORARIO_LABORAL.inicio, duracion)
            ocupadas = q.citas_del_doctor(con, doctor_id, fecha)

        resultado = buscar_disponibilidad(ocupadas, HORARIO_LABORAL, duracion)  # cálculo funcional
        if isinstance(resultado, Error):
            raise ReglaNegocioError(resultado.mensaje)
        libres = resultado.valor
        if date.fromisoformat(fecha) == self.hoy():  # hoy solo se ofrecen horas que no han pasado
            ahora = self.ahora()
            minuto_actual = ahora.hour * 60 + ahora.minute
            libres = [i for i in libres if i.inicio > minuto_actual]
        return {
            'ok': True,
            'intervalos': [{'inicio': i.inicio, 'fin': i.fin} for i in libres],
            'citas_ocupadas': [{'inicio': c.inicio, 'fin': c.inicio + c.duracion} for c in ocupadas],
        }

    # --- Agendar --------------------------------------------------------------------------------

    def agendar(self, doctor_id, fecha, inicio, duracion, paciente_nombre='', paciente_telefono='',
                paciente_id=None, paciente_correo='', especialidad=None):
        """Registra una cita. Si no se da ``paciente_id``, se registra un paciente nuevo.

        Se rechaza si: la fecha u hora ya pasaron, no cabe en la jornada, el médico está
        de baja o no atiende la especialidad, el médico ya tiene una cita a esa hora,
        o el paciente ya tiene otra cita a esa hora con cualquier médico.
        """
        fecha = validar.fecha(fecha)
        inicio = validar.entero(inicio, 'Inicio')
        self._exigir_no_pasado(fecha, inicio)
        duracion = validar.entero(duracion, 'Duración')
        validar.horario(inicio, duracion)
        if paciente_id is None:
            nombre, telefono, correo = validar.datos_paciente(paciente_nombre, paciente_telefono,
                                                              paciente_correo)
        else:
            paciente_id = validar.entero(paciente_id, 'Paciente')

        with self._conexion() as con, con.transaccion():
            q.exigir_doctor_activo(con, doctor_id)
            especialidad = self._especialidad_de_la_cita(con, doctor_id, especialidad)
            if q.se_empalma(q.citas_del_doctor(con, doctor_id, fecha), inicio, duracion):
                raise ReglaNegocioError('Ese horario ya está ocupado')

            if paciente_id is None:
                paciente_id = con.insertar('INSERT INTO pacientes(nombre,telefono,correo) '
                                           'OUTPUT INSERTED.id VALUES (?,?,?)', (nombre, telefono, correo))
            else:
                paciente = con.execute('SELECT nombre FROM pacientes WHERE id=?', (paciente_id,)).fetchone()
                if paciente is None:
                    raise ReglaNegocioError('Paciente no encontrado')
                nombre = paciente['nombre']
            q.exigir_paciente_libre(con, paciente_id, fecha, inicio, duracion)

            cita_id = con.insertar('''INSERT INTO citas(doctor_id,paciente_id,fecha,inicio,duracion,especialidad)
                                      OUTPUT INSERTED.id VALUES (?,?,?,?,?,?)''',
                                   (doctor_id, paciente_id, fecha, inicio, duracion, especialidad))
            mensaje = q.texto_confirmacion(cita_id, nombre, q.nombre_doctor(con, doctor_id),
                                           fecha, inicio, duracion)
        return {'ok': True, 'id': cita_id, 'paciente_id': paciente_id,
                'clave_paciente': validar.clave_paciente(paciente_id), 'estado': 'programada',
                'confirmacion': mensaje}

    @staticmethod
    def _especialidad_de_la_cita(con, doctor_id, pedida) -> str:
        """La especialidad pedida (o la principal del médico) si el médico la atiende."""
        if pedida:
            especialidad = normalizar(pedida) or str(pedida).strip()
        else:  # sin especialidad se usa la principal del médico
            principal = con.execute('SELECT especialidad FROM doctores WHERE id=?',
                                    (doctor_id,)).fetchone()['especialidad']
            especialidad = normalizar(principal) or principal
        if especialidad not in q.especialidades_de(con, doctor_id):
            raise ReglaNegocioError('El médico no atiende esa especialidad')
        return especialidad

    # --- Cancelar y reprogramar ---------------------------------------------------------------

    def cancelar(self, cita_id, motivo='Cancelada por recepción'):
        cita_id = validar.entero(cita_id, 'ID de cita')
        motivo = str(motivo or '').strip()[:250]
        with self._conexion() as con, con.transaccion():
            q.cita_vigente(con, cita_id)
            con.execute("UPDATE citas SET estado='cancelada',cancelacion_motivo=? WHERE id=?",
                        (motivo, cita_id))
        return {'ok': True, 'id': cita_id, 'estado': 'cancelada'}

    def medicos_para_reagendar(self, cita_id):
        """Médicos activos que atienden la especialidad de la cita."""
        cita_id = validar.entero(cita_id, 'ID de cita')
        with self._conexion() as con:
            cita = con.execute('SELECT especialidad FROM citas WHERE id=?', (cita_id,)).fetchone()
            if cita is None:
                raise ReglaNegocioError('Cita no encontrada')
            especialidad = normalizar(cita['especialidad']) or cita['especialidad']
            medicos = []
            for m in con.execute('SELECT id,nombre,especialidad FROM doctores '
                                 'WHERE activo=1 ORDER BY nombre').fetchall():
                especialidades = q.especialidades_de(con, m['id'])
                if especialidad in especialidades:
                    medicos.append(dict(m, especialidades=especialidades))
        return {'ok': True, 'especialidad': especialidad, 'doctores': medicos}

    def reprogramar(self, cita_id, doctor_id, fecha, inicio, duracion):
        """Cambia médico, fecha u hora de la cita conservando su folio y su paciente.

        También sirve para reagendar citas 'pendiente_reagendar' con otro médico, que
        debe atender la misma especialidad.
        """
        cita_id = validar.entero(cita_id, 'ID de cita')
        fecha = validar.fecha(fecha)
        inicio = validar.entero(inicio, 'Inicio')
        self._exigir_no_pasado(fecha, inicio)
        duracion = validar.entero(duracion, 'Duración')
        validar.horario(inicio, duracion)
        with self._conexion() as con, con.transaccion():
            cita = q.cita_vigente(con, cita_id)
            q.exigir_doctor_activo(con, doctor_id)
            especialidad = normalizar(cita['especialidad']) or cita['especialidad']
            if especialidad not in q.especialidades_de(con, doctor_id):
                raise ReglaNegocioError('El médico destino no atiende la especialidad de esta cita')
            if q.se_empalma(q.citas_del_doctor(con, doctor_id, fecha, excluir_id=cita_id), inicio, duracion):
                raise ReglaNegocioError('El nuevo horario ya está ocupado')
            q.exigir_paciente_libre(con, cita['paciente_id'], fecha, inicio, duracion, excluir_id=cita_id)

            con.execute("""UPDATE citas SET doctor_id=?,fecha=?,inicio=?,duracion=?,
                                            estado='programada',cancelacion_motivo='' WHERE id=?""",
                        (doctor_id, fecha, inicio, duracion, cita_id))
            paciente = con.execute('SELECT nombre FROM pacientes WHERE id=?',
                                   (cita['paciente_id'],)).fetchone()['nombre']
            mensaje = q.texto_confirmacion(cita_id, paciente, q.nombre_doctor(con, doctor_id),
                                           fecha, inicio, duracion, 'reprogramada')
        return {'ok': True, 'id': cita_id, 'estado': 'programada', 'confirmacion': mensaje}

    # --- Consultas --------------------------------------------------------------------------------

    def listar_citas(self, fecha=None, doctor_id=None):
        """Agenda con nombres de médico y paciente; opcionalmente de un día o de un médico."""
        sql = '''SELECT c.id,c.fecha,c.inicio,c.duracion,c.estado,c.especialidad,c.doctor_id,
                        d.nombre AS doctor_nombre, p.id AS paciente_id,
                        p.nombre AS paciente_nombre, p.telefono AS paciente_telefono
                 FROM citas c JOIN doctores d ON d.id=c.doctor_id
                              JOIN pacientes p ON p.id=c.paciente_id WHERE 1=1'''
        argumentos = []
        if fecha is not None:
            sql += ' AND c.fecha=?'
            argumentos.append(validar.fecha(fecha))
        if doctor_id:
            sql += ' AND c.doctor_id=?'
            argumentos.append(doctor_id)
        sql += ' ORDER BY c.fecha,c.inicio,c.id'
        with self._conexion() as con:
            return [dict(f) for f in con.execute(sql, argumentos)]

    def resumen(self):
        """Totales para el panel de administración."""
        with self._conexion() as con:
            def contar(sql):
                return con.execute(sql).fetchone()[0]
            return {
                'doctores': contar('SELECT COUNT(*) FROM doctores'),
                'pacientes': contar('SELECT COUNT(*) FROM pacientes'),
                'citas_programadas': contar("SELECT COUNT(*) FROM citas WHERE estado='programada'"),
                'citas_canceladas': contar("SELECT COUNT(*) FROM citas WHERE estado='cancelada'"),
                'citas_pendientes_reagendar': contar(
                    "SELECT COUNT(*) FROM citas WHERE estado='pendiente_reagendar'"),
            }
