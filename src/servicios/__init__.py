"""Reglas del hospital: todo lo que se puede hacer con médicos, pacientes y citas.

``HospitalService`` junta en una sola clase las operaciones de cada archivo:

- base.py:       conexión, fecha de hoy y datos iniciales.
- medicos.py:    catálogo, alta, baja y reactivación de médicos.
- pacientes.py:  registro de pacientes.
- citas.py:      horarios libres, agendar, cancelar, reprogramar y consultar.
- consultas.py:  consultas y comprobaciones que comparten los anteriores.

Uso:
    hospital = HospitalService()          # se conecta a SQL Server y prepara las tablas
    hospital.agendar('MED001', '2026-12-10', 540, 30, paciente_nombre='Ana Ruiz')
"""
from .base import ServicioBase
from .citas import Citas
from .medicos import Medicos
from .pacientes import Pacientes


class HospitalService(Medicos, Pacientes, Citas, ServicioBase):
    """Punto de entrada a las reglas del hospital (ver la lista de archivos arriba)."""
