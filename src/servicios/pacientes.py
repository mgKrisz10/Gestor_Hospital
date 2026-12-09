"""Registro de pacientes."""
from __future__ import annotations

from .. import validaciones as validar


class Pacientes:
    def registrar_paciente(self, nombre, telefono='', correo=''):
        nombre, telefono, correo = validar.datos_paciente(nombre, telefono, correo)
        with self._conexion() as con:
            paciente_id = con.insertar('INSERT INTO pacientes(nombre,telefono,correo) '
                                       'OUTPUT INSERTED.id VALUES (?,?,?)', (nombre, telefono, correo))
        return {'ok': True, 'paciente': {'id': paciente_id, 'clave': validar.clave_paciente(paciente_id),
                                         'nombre': nombre, 'telefono': telefono, 'correo': correo}}

    def listar_pacientes(self):
        with self._conexion() as con:
            return [dict(f, clave=validar.clave_paciente(f['id'])) for f in
                    con.execute('SELECT id,nombre,telefono,correo FROM pacientes ORDER BY id')]
