"""Cobertura de catálogo, múltiples especialidades, reagendado y fail closed."""
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from src.errores import ReglaNegocioError
from src.servicios import HospitalService
from src import basedatos
from src.basedatos import deteccion
from tests.apoyo import base_de_prueba, leer_cita

DATA=Path(__file__).resolve().parents[1]/'data'/'medicos_iniciales.json'


class EspecialidadesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.svc=HospitalService(base_de_prueba(),DATA)
        self.fecha=(self.svc.hoy()+timedelta(days=5)).isoformat()

    def test_catalogo_cerrado_sin_fisioterapia(self):
        self.assertIn('Cardiología',self.svc.listar_especialidades())
        self.assertIn('Neurocirugía',self.svc.listar_especialidades())
        self.assertNotIn('Fisioterapia',self.svc.listar_especialidades())
        with self.assertRaisesRegex(ReglaNegocioError,'no autorizada'):
            self.svc.registrar_doctor('MED900','Doctor Nuevo',especialidades=['Fisioterapia'])

    def test_medico_con_dos_especialidades_y_acento_compatible(self):
        self.svc.registrar_doctor('MED900','Doctora Alta',especialidades=['Cardiologia','Neurocirugía'])
        doc=next(d for d in self.svc.listar_doctores() if d['id']=='MED900')
        self.assertEqual(doc['especialidades'],['Cardiología','Neurocirugía'])
        self.assertEqual(self.svc.agendar('MED900',self.fecha,480,30,'Paciente Uno',especialidad='Neurocirugia')['estado'],'programada')

    def test_rechazar_especialidad_ajena_en_cita(self):
        with self.assertRaisesRegex(ReglaNegocioError,'no atiende'):
            self.svc.agendar('MED002',self.fecha,480,30,'Paciente Uno',especialidad='Dermatología')

    def test_reagendar_solo_medicos_compatibles(self):
        self.svc.registrar_doctor('MED900','Doctora Alta',especialidades=['Cardiología','Neurocirugía'])
        self.svc.registrar_doctor('MED901','Doctor Compatible',especialidades=['Neurocirugía'])
        cita=self.svc.agendar('MED900',self.fecha,480,30,paciente_nombre='Paciente',especialidad='Neurocirugía')
        compatibles=self.svc.medicos_para_reagendar(cita['id'])
        ids={d['id'] for d in compatibles['doctores']}
        self.assertIn('MED901',ids)
        self.assertNotIn('MED002',ids)
        with self.assertRaisesRegex(ReglaNegocioError,'no atiende'):
            self.svc.reprogramar(cita['id'],'MED002',self.fecha,540,30)
        self.assertEqual(self.svc.reprogramar(cita['id'],'MED901',self.fecha,540,30)['estado'],'programada')
        with self.svc._conexion() as con:
            self.assertEqual(con.execute('SELECT especialidad FROM citas WHERE id=?',(cita['id'],)).fetchone()[0],'Neurocirugía')

    def test_registro_duplicado_especialidades_rechazado(self):
        with self.assertRaisesRegex(ReglaNegocioError,'repitas'):
            self.svc.registrar_doctor('MED900','Doctora Alta',especialidades=['Cardiologia','Cardiología'])

    def test_reinicio_conserva_especialidad_cita(self):
        cita=self.svc.agendar('MED001',self.fecha,540,30,'Paciente')
        nuevo=HospitalService(self.svc.cadena_conexion,DATA)
        self.assertEqual(leer_cita(nuevo, cita['id'])['estado'],'programada')
        with nuevo._conexion() as con:
            spec=con.execute('SELECT especialidad FROM citas WHERE id=?',(cita['id'],)).fetchone()['especialidad']
            self.assertEqual(spec,'Medicina general')


class AdaptadorSqlServerSinInstanciaTests(unittest.TestCase):
    def test_sin_conexion_ni_sql_server_falla_con_mensaje_claro(self):
        sin_servidor=basedatos.SinSqlServer('No se encontró SQL Server en esta computadora')
        with patch.dict(os.environ,{},clear=True), \
             patch.object(deteccion,'ARCHIVO_CONEXION',Path('no_existe')/'conexion.txt'), \
             patch.object(deteccion,'detectar_conexion',side_effect=sin_servidor):
            with self.assertRaisesRegex(basedatos.SinSqlServer,'No se encontró SQL Server'):
                basedatos.cadena_conexion()
            with self.assertRaisesRegex(basedatos.SinSqlServer,'No se encontró SQL Server'):
                HospitalService(None,DATA)


    def test_conexion_desde_archivo_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            archivo=Path(tmp)/'conexion.txt'
            archivo.write_text('# comentario\n\nDRIVER={ODBC Driver 18 for SQL Server};SERVER=x\n',encoding='utf-8')
            with patch.dict(os.environ,{},clear=True), patch.object(deteccion,'ARCHIVO_CONEXION',archivo):
                self.assertEqual(basedatos.cadena_conexion(),'DRIVER={ODBC Driver 18 for SQL Server};SERVER=x')

    def test_fila_es_compatible_con_diccionario_y_posicion(self):
        value=basedatos.Fila(id=7,nombre='Paciente')
        self.assertEqual(value[0],7)
        self.assertEqual(value['nombre'],'Paciente')
        self.assertEqual(dict(value)['id'],7)

    def test_esquema_tsql_contiene_todas_las_entidades(self):
        schema=(Path(__file__).resolve().parents[1]/'sqlserver'/'schema.sql').read_text(encoding='utf-8')
        for name in ('doctores','pacientes','citas','usuarios',
                     'suspensiones_doctor','especialidades_hospital','doctor_especialidades'):
            self.assertIn('dbo.'+name,schema)
        self.assertGreaterEqual(len(basedatos.lotes_esquema()),9)

    def test_insercion_devuelve_identity_y_convierte_tipos(self):
        class Cursor:
            rowcount=1
            description=[('id',)+(None,)*6,('fecha',)+(None,)*6,('creado_en',)+(None,)*6]
            def execute(self,sql,*args):
                self.sql,self.args=sql,args
                return self
            def fetchall(self): return [(99,date(2026,12,5),datetime(2026,12,1,9,30,5))]
            def close(self): self.cerrado=True
        class Raw:
            def __init__(self): self.c=Cursor()
            def cursor(self): return self.c
        raw=Raw()
        con=basedatos.Conexion(raw)
        nuevo=con.insertar('INSERT INTO pacientes(nombre,telefono) OUTPUT INSERTED.id VALUES (?,?)',('A','123'))
        self.assertEqual(nuevo,99)
        self.assertEqual(raw.c.args,('A','123'))
        self.assertTrue(raw.c.cerrado)
        fila=con.execute('SELECT id,fecha,creado_en FROM x').fetchone()
        self.assertEqual(fila['fecha'],'2026-12-05')
        self.assertEqual(fila['creado_en'],'2026-12-01 09:30:05')


if __name__=='__main__': unittest.main()
