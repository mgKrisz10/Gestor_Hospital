"""MedAgenda: lógica del gestor de citas (Python).

Mapa del código, de la entrada a la base de datos:

    app.py              Arranca todo: conecta con SQL Server y abre el navegador.
    servidor.py         Servidor HTTP: entrega la página y atiende /api/...
    api.py              Una función por cada dirección de la API, con sus permisos.
    autenticacion.py    Cuentas, contraseñas, sesiones y roles.
    servicios/          Reglas del hospital: médicos, pacientes y citas.
    horarios.py         Cálculo de horarios libres (programación funcional).
    validaciones.py     Revisión de fechas, números y datos de pacientes.
    especialidades.py   Catálogo de especialidades del hospital.
    errores.py          Errores que se muestran a quien usa el sistema.
    basedatos/          Conexión con Microsoft SQL Server.
"""
