"""Servidor HTTP: entrega la página web y atiende las peticiones a /api/...

Por cada petición:

1. Si la dirección empieza con /api/, busca la ruta en api.py.
2. Revisa la sesión (encabezado ``Authorization: Bearer <token>``) y el rol.
3. Ejecuta la ruta y responde en JSON.
4. Cualquier otra dirección se busca como archivo dentro de frontend/.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import api
from .autenticacion import AutenticacionService
from .basedatos import ROOT
from .errores import AccesoDenegado, ReglaNegocioError, SinSesion
from .servicios import HospitalService

FRONTEND = ROOT / 'frontend'
TAMANO_MAXIMO_JSON = 8192
# Tipos fijos: en Windows, mimetypes puede leer valores incorrectos del registro
# y el navegador se niega a ejecutar un .js que no llegue como JavaScript.
TIPOS = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
         '.js': 'text/javascript; charset=utf-8'}

# Una sola instancia de cada servicio para todo el servidor (las pruebas las reemplazan).
HOSPITAL: HospitalService | None = None
AUTENTICACION: AutenticacionService | None = None


def hospital() -> HospitalService:
    global HOSPITAL
    if HOSPITAL is None:
        HOSPITAL = HospitalService()
    return HOSPITAL


def autenticacion() -> AutenticacionService:
    global AUTENTICACION
    if AUTENTICACION is None:
        AUTENTICACION = AutenticacionService(hospital().cadena_conexion)
    return AUTENTICACION


class ManejadorHTTP(BaseHTTPRequestHandler):
    # HTTP/1.1 permite que el navegador reutilice la conexión para varios archivos
    # en lugar de abrir una nueva por cada uno. Para eso, cada respuesta lleva
    # Content-Length y el cuerpo de cada petición se lee completo antes de responder.
    protocol_version = 'HTTP/1.1'
    timeout = 30  # segundos que una conexión inactiva puede quedarse abierta

    def do_GET(self):
        self._atender('GET')

    def do_POST(self):
        self._atender('POST')

    def _atender(self, metodo):
        direccion = urlparse(self.path)
        try:
            self._cuerpo = self._leer_cuerpo() if metodo == 'POST' else b''
            if direccion.path.startswith('/api/'):
                codigo, respuesta = self._llamar_api(metodo, direccion)
                self._enviar_json(codigo, respuesta)
            elif metodo == 'GET':
                self._enviar_archivo('index.html' if direccion.path == '/' else direccion.path.lstrip('/'))
            else:
                self._enviar_json(404, {'ok': False, 'error': 'Ruta desconocida'})
        except Exception as exc:
            self._enviar_error(exc)

    def _llamar_api(self, metodo, direccion):
        ruta, variables = api.buscar_ruta(metodo, direccion.path)
        if ruta is None:
            return 404, {'ok': False, 'error': 'Ruta desconocida'}
        token = self._token()
        auth = autenticacion()
        usuario = None if ruta.publica else auth.validar(token)   # 401 si no hay sesión
        datos = self._leer_json() if metodo == 'POST' else {}
        if ruta.roles:
            auth.exigir(usuario, *ruta.roles)                       # 403 si el rol no puede
        consulta = {clave: valores[0] for clave, valores in parse_qs(direccion.query).items()}
        peticion = api.Peticion(hospital(), auth, usuario, token, variables, consulta, datos)
        resultado = ruta.funcion(peticion)
        return resultado if isinstance(resultado, tuple) else (200, resultado)

    def _token(self):
        encabezado = self.headers.get('Authorization', '')
        return encabezado[7:].strip() if encabezado.startswith('Bearer ') else None

    def _leer_cuerpo(self) -> bytes | None:
        """Lee el cuerpo completo de un POST, para no dejar datos en la conexión.

        Devuelve None si falta Content-Length o es demasiado grande; en ese caso
        no se lee y la conexión se cierra al responder.
        """
        try:
            tamano = int(self.headers.get('Content-Length', '-1'))
        except ValueError:
            tamano = -1
        if tamano < 0 or tamano > TAMANO_MAXIMO_JSON:
            self.close_connection = True
            return None
        return self.rfile.read(tamano)

    def _leer_json(self) -> dict:
        if self._cuerpo is None:
            raise ReglaNegocioError('JSON inválido o demasiado grande')
        datos = json.loads(self._cuerpo.decode('utf-8'))
        if not isinstance(datos, dict):
            raise ReglaNegocioError('Se esperaba un objeto JSON')
        return datos

    # --- Respuestas ------------------------------------------------------------------------

    def _enviar(self, codigo, contenido: bytes, tipo: str):
        self.send_response(codigo)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(contenido)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(contenido)

    def _enviar_json(self, codigo, objeto):
        self._enviar(codigo, json.dumps(objeto, ensure_ascii=False).encode('utf-8'),
                     'application/json; charset=utf-8')

    def _enviar_error(self, exc):
        if isinstance(exc, SinSesion):
            return self._enviar_json(401, {'ok': False, 'error': str(exc)})
        if isinstance(exc, AccesoDenegado):
            return self._enviar_json(403, {'ok': False, 'error': str(exc)})
        if isinstance(exc, (ReglaNegocioError, ValueError, UnicodeError)):  # incluye JSON mal formado
            return self._enviar_json(400, {'ok': False, 'error': str(exc)})
        print('[ERROR]', repr(exc))
        return self._enviar_json(500, {'ok': False, 'error': 'Error interno del servidor'})

    def _enviar_archivo(self, nombre):
        """Archivo de frontend/; nunca algo fuera de esa carpeta."""
        ruta = (FRONTEND / nombre).resolve()
        if ruta == FRONTEND or FRONTEND not in ruta.parents or not ruta.is_file():
            return self._enviar(404, b'Not found', 'text/plain; charset=utf-8')
        tipo = TIPOS.get(ruta.suffix.lower(), 'application/octet-stream')
        return self._enviar(200, ruta.read_bytes(), tipo)

    def log_message(self, formato, *args):
        print(f'[servidor] {self.address_string()} - {formato % args}')


class ServidorHTTP(ThreadingHTTPServer):
    # Conexiones que pueden esperar a ser aceptadas. El valor por omisión es 5 y la
    # página pide unos 12 archivos a la vez al cargar; en Windows las conexiones que
    # no caben se rechazan y el navegador muestra ERR_CONNECTION_RESET.
    request_queue_size = 64


def main(host='127.0.0.1', puerto=8000):
    # Conectar a SQL Server antes de abrir el puerto: si algo falla, se ve de inmediato.
    hospital()
    autenticacion()
    servidor = ServidorHTTP((host, puerto), ManejadorHTTP)
    print('MedAgenda - Gestor de citas médicas')
    print(f'Servidor: http://{host}:{puerto}')
    print('Ctrl+C para detener el servidor.')
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
