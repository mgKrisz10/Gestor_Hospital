"""Rutas de la API: qué hace el servidor con cada dirección /api/...

Cada ruta es una función corta precedida por ``@ruta``, que indica:

- el método (GET para consultar, POST para cambiar algo) y la dirección;
  las partes entre llaves son variables: '/api/citas/{id}/cancelar';
- quién puede usarla (``roles``). Sin ``roles``, basta con haber iniciado sesión.
  Con ``publica=True`` no hace falta sesión (solo el inicio de sesión).

La función recibe una ``Peticion`` y devuelve el diccionario que se envía como
JSON (código 200), o una tupla ``(codigo, diccionario)``. Los errores (datos
inválidos, sin permiso...) se lanzan como excepciones y servidor.py los convierte
en la respuesta HTTP correspondiente.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import validaciones as validar
from .autenticacion import AutenticacionService, Usuario
from .errores import AccesoDenegado, ReglaNegocioError
from .servicios import HospitalService

ADMIN = 'administrador'
RECEPCION = 'recepcion'
DOCTOR = 'doctor'
PACIENTE = 'paciente'


@dataclass
class Peticion:
    hospital: HospitalService
    auth: AutenticacionService
    usuario: Usuario | None          # None solo en rutas públicas
    token: str | None
    variables: dict = field(default_factory=dict)  # partes {entre llaves} de la dirección
    consulta: dict = field(default_factory=dict)   # ?clave=valor de la dirección
    datos: dict = field(default_factory=dict)      # cuerpo JSON (solo POST)

    def param(self, nombre, predeterminado=''):
        return self.consulta.get(nombre, predeterminado)


@dataclass(frozen=True)
class Ruta:
    metodo: str
    partes: tuple[str, ...]
    funcion: object
    roles: tuple[str, ...] | None
    publica: bool

    def coincide(self, metodo: str, partes: list[str]) -> dict | None:
        """Las variables de la dirección si coincide, o None."""
        if metodo != self.metodo or len(partes) != len(self.partes):
            return None
        variables = {}
        for patron, valor in zip(self.partes, partes):
            if patron.startswith('{'):
                variables[patron[1:-1]] = valor
            elif patron != valor:
                return None
        return variables


RUTAS: list[Ruta] = []


def ruta(metodo, direccion, roles=None, publica=False):
    def registrar(funcion):
        RUTAS.append(Ruta(metodo, tuple(direccion.strip('/').split('/')), funcion,
                          tuple(roles) if roles else None, publica))
        return funcion
    return registrar


def buscar_ruta(metodo: str, direccion: str):
    partes = direccion.strip('/').split('/')
    for r in RUTAS:
        variables = r.coincide(metodo, partes)
        if variables is not None:
            return r, variables
    return None, None


# ========================= Sesión =========================

@ruta('POST', '/api/auth/login', publica=True)
def iniciar_sesion(p: Peticion):
    return p.auth.login(p.datos.get('usuario'), p.datos.get('password'), p.datos.get('doctor_id'))


@ruta('POST', '/api/auth/logout')
def cerrar_sesion(p: Peticion):
    return p.auth.logout(p.token)


# ========================= Médicos =========================

@ruta('GET', '/api/doctores')
def doctores_activos(p: Peticion):
    return {'ok': True, 'doctores': p.hospital.listar_doctores()}


@ruta('GET', '/api/especialidades')
def especialidades(p: Peticion):
    return {'ok': True, 'especialidades': p.hospital.listar_especialidades()}


@ruta('GET', '/api/doctores/directorio', roles=[ADMIN, RECEPCION])
def directorio(p: Peticion):
    return {'ok': True, 'doctores': p.hospital.directorio_medicos()}


@ruta('GET', '/api/doctores/admin', roles=[ADMIN])
def doctores_para_administrar(p: Peticion):
    return {'ok': True, 'doctores': p.hospital.listar_doctores_todos()}


@ruta('GET', '/api/doctores/{id}/impacto', roles=[ADMIN])
def impacto_de_baja(p: Peticion):
    return p.hospital.impacto_doctor(p.variables['id'])


@ruta('POST', '/api/doctores', roles=[ADMIN])
def registrar_doctor(p: Peticion):
    d = p.datos
    return 201, p.hospital.registrar_doctor(d.get('id'), d.get('nombre'), d.get('especialidad'),
                                            d.get('especialidades'))


@ruta('POST', '/api/doctores/{id}/baja', roles=[ADMIN])
def dar_baja_doctor(p: Peticion):
    return p.hospital.dar_baja_doctor(p.variables['id'])


@ruta('POST', '/api/doctores/{id}/reactivar', roles=[ADMIN])
def reactivar_doctor(p: Peticion):
    return p.hospital.reactivar_doctor(p.variables['id'])


# ========================= Horarios y citas =========================

@ruta('GET', '/api/disponibilidad')
def disponibilidad(p: Peticion):
    doctor_id = p.param('doctor')
    if p.usuario.rol == DOCTOR and doctor_id != p.usuario.doctor_id:
        raise AccesoDenegado('Solo puedes consultar la disponibilidad propia')
    return p.hospital.disponibilidad(doctor_id, p.param('fecha'), p.param('duracion', '30'))


@ruta('GET', '/api/citas')
def ver_citas(p: Peticion):
    """Cada rol ve solo lo suyo: el doctor su consultorio y el paciente sus propias citas."""
    doctor_id = p.usuario.doctor_id if p.usuario.rol == DOCTOR else None
    citas = p.hospital.listar_citas(doctor_id=doctor_id)
    if p.usuario.rol == PACIENTE:
        citas = [c for c in citas if c['paciente_id'] == p.usuario.paciente_id]
    return {'ok': True, 'citas': citas}


@ruta('GET', '/api/citas/{id}/medicos-compatibles', roles=[ADMIN, RECEPCION])
def medicos_compatibles(p: Peticion):
    return p.hospital.medicos_para_reagendar(p.variables['id'])


@ruta('POST', '/api/citas', roles=[ADMIN, RECEPCION])
def agendar(p: Peticion):
    d = p.datos
    return 201, p.hospital.agendar(
        d.get('doctor_id'), d.get('fecha'), d.get('inicio'), d.get('duracion'),
        d.get('paciente_nombre'), d.get('paciente_telefono', ''), d.get('paciente_id'),
        d.get('paciente_correo', ''), d.get('especialidad'))


@ruta('POST', '/api/citas/{id}/cancelar', roles=[ADMIN, RECEPCION])
def cancelar(p: Peticion):
    return p.hospital.cancelar(p.variables['id'], p.datos.get('motivo', 'Cancelada por recepción'))


@ruta('POST', '/api/citas/{id}/reprogramar', roles=[ADMIN, RECEPCION])
def reprogramar(p: Peticion):
    d = p.datos
    return p.hospital.reprogramar(p.variables['id'], d.get('doctor_id'), d.get('fecha'),
                                  d.get('inicio'), d.get('duracion'))


# ========================= Pacientes =========================

@ruta('GET', '/api/pacientes', roles=[ADMIN, RECEPCION])
def pacientes(p: Peticion):
    return {'ok': True, 'pacientes': p.hospital.listar_pacientes()}


@ruta('POST', '/api/pacientes', roles=[ADMIN, RECEPCION])
def registrar_paciente(p: Peticion):
    d = p.datos
    return 201, p.hospital.registrar_paciente(d.get('nombre'), d.get('telefono', ''), d.get('correo', ''))


@ruta('GET', '/api/paciente-demo', roles=[ADMIN, RECEPCION])
def paciente_demo(p: Peticion):
    """Paciente ligado a la cuenta de demostración 'paciente' (casilla «Asociar a la cuenta paciente»)."""
    cuenta = next(u for u in p.auth.usuarios() if u['usuario'] == 'paciente')
    return {'ok': True, 'paciente': {'id': cuenta['paciente_id'],
                                     'clave': validar.clave_paciente(cuenta['paciente_id']),
                                     'nombre': cuenta['nombre']}}


# ========================= Administración =========================

@ruta('GET', '/api/resumen', roles=[ADMIN])
def resumen(p: Peticion):
    return {'ok': True, 'resumen': p.hospital.resumen()}


@ruta('GET', '/api/usuarios', roles=[ADMIN])
def usuarios(p: Peticion):
    return {'ok': True, 'usuarios': p.auth.usuarios()}


@ruta('POST', '/api/usuarios', roles=[ADMIN])
def crear_usuario(p: Peticion):
    d = p.datos
    return 201, p.auth.crear_usuario(d.get('usuario'), d.get('nombre'), d.get('rol'), d.get('password'),
                                     d.get('doctor_id'), d.get('paciente_id'))


@ruta('POST', '/api/usuarios/{id}/editar', roles=[ADMIN])
def editar_usuario(p: Peticion):
    d = p.datos
    if str(p.usuario.id) == p.variables['id'] and d.get('rol') != ADMIN:
        raise ReglaNegocioError('No puedes quitarte el perfil de administrador')
    return p.auth.actualizar_usuario(p.variables['id'], d.get('usuario'), d.get('nombre'), d.get('rol'),
                                     d.get('password'), d.get('doctor_id'), d.get('paciente_id'))


@ruta('POST', '/api/usuarios/{id}/eliminar', roles=[ADMIN])
def eliminar_usuario(p: Peticion):
    """Si se borra la última cuenta activa de un médico, el médico se da de baja
    y sus citas futuras quedan pendientes de reagendar."""
    cuentas = p.auth.usuarios()
    cuenta = next((u for u in cuentas if str(u['id']) == p.variables['id']), None)
    if cuenta and cuenta['rol'] == DOCTOR and cuenta['doctor_id']:
        otras = [u for u in cuentas if u['rol'] == DOCTOR and u['doctor_id'] == cuenta['doctor_id']
                 and u['activo'] and u['id'] != cuenta['id']]
        if not otras and p.hospital.doctor_activo(cuenta['doctor_id']):
            p.hospital.dar_baja_doctor(cuenta['doctor_id'])
    return p.auth.eliminar_usuario(p.variables['id'], p.usuario.id)
