# MedAgenda - Gestor de citas médicas

Proyecto de Paradigmas de Programación, ESCOM, grupo 3CV4.

Sistema local para agendar citas en un hospital: recepción busca horarios libres y registra citas, cada médico ve su agenda, cada paciente ve su calendario y administración maneja médicos y cuentas. Está hecho con **Python** (servidor y reglas), **Microsoft SQL Server** (datos) y **HTML/CSS/JavaScript** (pantallas).

## Ejecutar

En Windows basta con descargar el repositorio y abrir **`INICIAR.bat`** (necesita Python 3.10 o superior):

1. La primera vez instala `pyodbc`, el controlador de Python para SQL Server.
2. Busca SQL Server en la computadora, crea la base `GestorHospital` si no existe y guarda la conexión en `sqlserver/conexion.txt`.
3. Abre el navegador en `http://127.0.0.1:8000`.

Si la computadora no tiene SQL Server o el ODBC Driver, `INICIAR.bat` ofrece instalarlos con **`INSTALAR_SQLSERVER.bat`** (SQL Server 2022 Express y ODBC Driver 18). Para usar otro servidor o un usuario de SQL Server, ver **[`sqlserver/INSTRUCCIONES.md`](sqlserver/INSTRUCCIONES.md)**. Fuera de Windows: `python -m pip install -r requirements.txt` y `python app.py`.

No abras `frontend/index.html` con doble clic: la página necesita el servidor de Python.

## Cuentas de prueba

Todas usan la contraseña **`Demo2026!`**.

| Usuario | Rol | Qué ve |
|---|---|---|
| `admin` | Administrador | Todo: citas, pacientes, médicos, cuentas y resumen |
| `recepcion` | Recepción | Buscar horarios, registrar/cancelar/reprogramar citas, pacientes y directorio |
| `doctora`, `doctor_carlos`, `doctora_sofia` | Doctor (MED001, MED002, MED003) | Solo las citas de su consultorio |
| `paciente` | Paciente | Calendario con sus propias citas |

Los médicos también pueden entrar con el botón **Doctor** usando su ID (`MED001`) y contraseña. Los pacientes pueden usar su clave (`PAC-000001`) en lugar del usuario; la contraseña sigue siendo obligatoria.

## Qué hace

- **Horarios libres:** por médico, fecha y duración, dentro de la jornada de 08:00 a 14:00 (hora de Ciudad de México).
- **Citas:** registrar, cancelar y reprogramar. No se permiten empalmes ni del médico ni del paciente (con cualquier médico), ni fechas u horas que ya pasaron.
- **Especialidades:** catálogo cerrado del hospital; un médico puede tener varias. Cada cita guarda su especialidad y solo se reprograma con médicos que la atiendan.
- **Baja de médicos:** sus citas futuras quedan *pendientes de reagendar* (no se borran) y sus cuentas se desactivan. Al reactivarlo, sus cuentas vuelven; las citas se reasignan una por una. Borrar la última cuenta de un médico también lo da de baja.
- **Confirmación:** al registrar o reprogramar una cita se muestra el comprobante con folio, paciente, médico, fecha y horario.
- **Cuentas:** administración crea, edita y elimina cuentas. Las contraseñas se guardan con PBKDF2-HMAC-SHA256 y sal, nunca como texto.

## Cómo está organizado el código

```
app.py                  Arranca todo: conecta con SQL Server y abre el navegador.
INICIAR.bat             Doble clic para iniciar en Windows.
INSTALAR_SQLSERVER.bat  Instala SQL Server Express y el ODBC Driver si faltan.

src/                    Servidor y reglas (Python)
  servidor.py           Servidor HTTP: entrega la página y atiende /api/...
  api.py                Una función corta por cada dirección de la API, con sus permisos.
  autenticacion.py      Cuentas, contraseñas, sesiones y roles.
  servicios/            Reglas del hospital, un archivo por tema:
    base.py               conexión, fecha de hoy y datos iniciales
    medicos.py            catálogo, alta, baja y reactivación
    pacientes.py          registro de pacientes
    citas.py              horarios libres, agendar, cancelar, reprogramar
    consultas.py          comprobaciones compartidas (empalmes, médico activo...)
  horarios.py           Cálculo de horarios libres (programación funcional).
  validaciones.py       Revisión de fechas, números y datos de pacientes.
  especialidades.py     Catálogo de especialidades.
  errores.py            Errores que se muestran a quien usa el sistema.
  basedatos/            Conexión con SQL Server (detección y consultas).

frontend/               Pantallas (HTML, CSS y JavaScript)
  index.html            La única página; cada sección indica qué archivo de js/ la controla.
  estilos.css           Estilos, por secciones.
  js/main.js            Conecta cada botón con su función (empezar a leer aquí).
  js/sesion.js          Inicio de sesión y qué secciones ve cada rol.
  js/disponibilidad.js  Buscar horarios y registrar citas.
  js/agenda.js          Tabla de citas, cancelar y reprogramar.
  js/calendario.js      Calendario del paciente.
  js/pacientes.js, medicos.js, usuarios.js   El resto de las pantallas.
  js/api.js, estado.js, util.js              Piezas compartidas.

sqlserver/              Esquema de la base e instrucciones de conexión.
data/                   Médicos de demostración que se cargan al iniciar.
tests/                  Pruebas automatizadas.
docs/                   Diagrama de clases, guía de pruebas manuales y reportes.
```

### Seguir una acción de principio a fin

Por ejemplo, cuando recepción pulsa **Confirmar cita**:

1. `frontend/js/main.js` conecta el botón `#book` con `registrarCita()`.
2. `registrarCita()` en `frontend/js/disponibilidad.js` envía `POST /api/citas` con los datos.
3. `src/servidor.py` recibe la petición, busca la ruta en `src/api.py`, revisa la sesión y que el rol sea recepción o administración.
4. La función `agendar()` de `src/api.py` llama a `HospitalService.agendar()` en `src/servicios/citas.py`.
5. `agendar()` valida los datos (`validaciones.py`), revisa empalmes (`servicios/consultas.py`) y guarda la cita en SQL Server dentro de una transacción.
6. La respuesta vuelve como JSON y la pantalla actualiza la agenda.

### Paradigmas que se usan

- **Funcional:** `src/horarios.py` calcula los horarios libres solo con funciones puras y datos inmutables (`map`, `filter`, `reduce`, composición de funciones y resultados `Exito`/`Error`).
- **Orientado a objetos:** los servicios son clases (`HospitalService` se arma con una clase por tema) y los datos que viajan son `dataclass`.
- **Por eventos:** la interfaz reacciona a clics y formularios (`frontend/js/main.js`).

El [diagrama de clases](docs/diagrama_clases.svg) muestra cómo se relacionan.

## Pruebas

```bash
python -m unittest discover -s tests -v
```

En Windows también funciona `ejecutar_pruebas.bat`. Las pruebas que guardan datos usan una base **solo para pruebas**: sin configuración usan el SQL Server local y la base `GestorHospital_Pruebas`, que se crea sola. Cada prueba borra y recrea las tablas, por eso se niegan a usar una base cuyo nombre no contenga `prueba` o `test`. Sin SQL Server, esas pruebas se omiten y solo corren las demás. Para las pruebas manuales, ver [`docs/guion_laboratorio.md`](docs/guion_laboratorio.md).

## Base de datos

El esquema está en `sqlserver/schema.sql` y se aplica al iniciar sin borrar tablas ni datos. Las operaciones que revisan horarios y guardan citas usan una transacción con un bloqueo, así que dos personas no pueden reservar el mismo horario al mismo tiempo. Para reiniciar los datos, cierra el servidor y borra las tablas de `GestorHospital`; al iniciar se crean de nuevo con los datos de demostración.

Nunca subas a GitHub `sqlserver/conexion.txt` ni `conexion_pruebas.txt`: están en `.gitignore` porque pueden tener contraseñas.

## Privacidad

Es un sistema local para la clase y usa datos ficticios. Tiene control de acceso en el servidor, sesiones temporales y contraseñas protegidas, pero no está auditado ni preparado para un hospital real o expedientes clínicos.
