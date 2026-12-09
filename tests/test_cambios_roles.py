"""Cobertura de las agendas médicas, bajas y directorio para recepción."""
import json
import tempfile
import threading
import unittest
from datetime import timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.autenticacion import AutenticacionService, SinSesion
from src.errores import ReglaNegocioError
from src.servicios import HospitalService
import src.servidor as api
from tests.apoyo import base_de_prueba, leer_cita

DATA = Path(__file__).resolve().parents[1] / 'data' / 'medicos_iniciales.json'


class BajaYDirectorioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = base_de_prueba()
        self.svc = HospitalService(self.path, DATA)
        self.auth = AutenticacionService(self.path)
        self.fecha = (self.svc.hoy() + timedelta(days=3)).isoformat()
        # Estas pruebas ejercitan baja/ocupación; el destino comparte también
        # la especialidad de la cita. La incompatibilidad se prueba por separado.
        with self.svc._conexion() as con:
            con.execute('''INSERT INTO doctor_especialidades(doctor_id,especialidad) SELECT ?,?
                WHERE NOT EXISTS (SELECT 1 FROM doctor_especialidades WHERE doctor_id=? AND especialidad=?)''',
                ('MED002','Medicina general','MED002','Medicina general'))

    def test_baja_deja_pendientes_y_conserva_folio_y_paciente(self):
        cita = self.svc.agendar('MED001', self.fecha, 540, 30, paciente_id=1)
        efecto = self.svc.dar_baja_doctor('MED001')
        self.assertEqual(efecto['pendientes_reagendar'], [cita['id']])
        anterior = leer_cita(self.svc, cita['id'])
        self.assertEqual(anterior['estado'], 'pendiente_reagendar')
        self.assertEqual(anterior['paciente_id'], 1)
        self.assertEqual(self.svc.resumen()['citas_pendientes_reagendar'], 1)
        self.assertEqual(self.svc.resumen()['citas_canceladas'], 0)
        with self.assertRaises(SinSesion):
            self.auth.login('doctora', 'Demo2026!')
        nuevo = self.svc.reprogramar(cita['id'], 'MED002', self.fecha, 600, 30)
        self.assertEqual(nuevo['estado'], 'programada')
        posterior = leer_cita(self.svc, cita['id'])
        self.assertEqual(posterior['id'], cita['id'])
        self.assertEqual(posterior['doctor_id'], 'MED002')
        self.assertEqual(posterior['estado'], 'programada')
        self.assertEqual(self.svc.resumen()['citas_pendientes_reagendar'], 0)

    def test_baja_no_reprograma_si_nuevo_horario_esta_ocupado(self):
        cita = self.svc.agendar('MED001', self.fecha, 540, 30, paciente_id=1)
        self.svc.agendar('MED002', self.fecha, 540, 30, paciente_nombre='Otra persona')
        self.svc.dar_baja_doctor('MED001')
        with self.assertRaisesRegex(ReglaNegocioError, 'ocupado'):
            self.svc.reprogramar(cita['id'], 'MED002', self.fecha, 540, 30)
        self.assertEqual(leer_cita(self.svc, cita['id'])['estado'], 'pendiente_reagendar')

    def test_pendiente_puede_cancelarse_por_peticion(self):
        cita = self.svc.agendar('MED001', self.fecha, 540, 30, paciente_id=1)
        self.svc.dar_baja_doctor('MED001')
        result = self.svc.cancelar(cita['id'], motivo='El paciente no desea reprogramar')
        self.assertEqual(result['estado'], 'cancelada')

    def test_directorio_no_revela_informacion_personal(self):
        self.svc.agendar('MED001', self.fecha, 540, 30, paciente_nombre='Nombre Confidencial', paciente_telefono='5555123456')
        self.svc.dar_baja_doctor('MED001')
        d = self.svc.directorio_medicos()
        med = next(x for x in d if x['id']=='MED001')
        self.assertEqual(med['activo'], 0)
        self.assertEqual(med['citas_por_reagendar'], 1)
        self.assertEqual(med['citas_programadas'], 0)
        self.assertNotIn('Nombre Confidencial', json.dumps(d))
        self.assertNotIn('5555123456', json.dumps(d))

    def test_doctora_ve_solo_su_agenda_y_personal_solo_directorio(self):
        self.svc.agendar('MED001', self.fecha, 540, 30, paciente_nombre='Paciente Uno')
        self.svc.agendar('MED002', self.fecha, 540, 30, paciente_nombre='Paciente Dos')
        viejo_svc, viejo_auth = api.HOSPITAL, api.AUTENTICACION
        api.HOSPITAL, api.AUTENTICACION = self.svc, self.auth
        server = ThreadingHTTPServer(('127.0.0.1', 0), api.ManejadorHTTP)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join(timeout=5),
                                 setattr(api, 'HOSPITAL', viejo_svc), setattr(api, 'AUTENTICACION', viejo_auth)))
        base = f'http://127.0.0.1:{server.server_port}'

        def req(path, role):
            token = self.auth.login(role, 'Demo2026!')['token']
            request = Request(base+path,headers={'Authorization':'Bearer '+token})
            try:
                with urlopen(request, timeout=5) as res:
                    return res.status, json.loads(res.read())
            except HTTPError as err:
                return err.code, json.loads(err.read())

        status, doc = req('/api/citas', 'doctora')
        self.assertEqual(status, 200)
        self.assertEqual(len(doc['citas']), 1)
        self.assertEqual(doc['citas'][0]['doctor_id'], 'MED001')
        status, directory = req('/api/doctores/directorio', 'recepcion')
        self.assertEqual(status, 200)
        self.assertTrue(all('paciente_nombre' not in d for d in directory['doctores']))
        self.assertEqual(req('/api/pacientes', 'paciente')[0], 403)
        self.assertEqual(req('/api/doctores/admin', 'recepcion')[0], 403)
        self.assertEqual(req('/api/doctores/directorio', 'paciente')[0], 403)


if __name__ == '__main__':
    unittest.main()
