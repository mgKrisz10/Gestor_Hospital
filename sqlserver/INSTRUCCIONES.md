# Configuración de SQL Server

MedAgenda guarda toda la información en Microsoft SQL Server 2019 o posterior.

## Inicio automático (Windows)

Abre `INICIAR.bat`. No hace falta configurar nada si SQL Server está en la misma computadora y tu usuario de Windows puede entrar en él (lo normal al instalar SQL Server Express):

- Instala `pyodbc` si falta.
- Prueba las instancias que Windows tiene registradas y después `localhost\SQLEXPRESS`, `localhost` y `(localdb)\MSSQLLocalDB`, con ODBC Driver 18 (o 17) y autenticación de Windows.
- Crea la base `GestorHospital` si no existe y guarda la conexión en `sqlserver/conexion.txt` (está en `.gitignore`). Para volver a detectar, borra ese archivo.
- Si no encuentra SQL Server o el driver, ofrece ejecutar `INSTALAR_SQLSERVER.bat`, que instala con `winget` lo que falte: **ODBC Driver 18** y **SQL Server 2022 Express**. Windows pedirá permiso de administrador. Si `winget` falla, el script muestra los enlaces de descarga de Microsoft.

Las secciones siguientes solo hacen falta para usar otro servidor, un usuario de SQL Server o un equipo sin Windows.

## 1. Preparar SQL Server a mano

1. Instala **SQL Server 2019+** (la edición Express gratuita es suficiente) o usa una instancia existente.
2. Instala **Microsoft ODBC Driver 18 for SQL Server**.
3. Desde la raíz del proyecto instala el controlador de Python:

   ```powershell
   python -m pip install -r requirements.txt
   ```

La aplicación crea la base indicada en la conexión si no existe, siempre que el usuario tenga permiso para crear bases de datos. Si no lo tiene, créala en SSMS con `CREATE DATABASE GestorHospital;`.

## 2. Indicar la conexión

Si se indica una conexión, la aplicación no detecta nada y usa esa. Elige una de estas dos opciones. **No subas contraseñas a GitHub.**

**Opción A, archivo local** (recomendada para usar `INICIAR.bat`): copia `sqlserver/conexion.ejemplo.txt` como `sqlserver/conexion.txt` y deja una sola línea con tu cadena. El archivo está en `.gitignore`.

**Opción B, variable de entorno** (PowerShell, solo para esa terminal):

```powershell
$env:HOSPITAL_SQLSERVER_CONNECTION_STRING = "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost\SQLEXPRESS;DATABASE=GestorHospital;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
```

La variable tiene prioridad sobre el archivo.

- `Trusted_Connection=yes` usa tu usuario de Windows. Para un usuario de SQL Server, cámbialo por `UID=...;PWD=...;`.
- `TrustServerCertificate=yes` es necesario en una instalación local, cuyo certificado es autofirmado. En un servidor remoto o de producción usa `TrustServerCertificate=no` y un certificado TLS válido.

## 3. Iniciar

```powershell
python app.py
```

O doble clic en `INICIAR.bat`. Al iniciar se ejecuta `sqlserver/schema.sql`, que crea solo las tablas que falten y nunca borra datos. Si la conexión falla, la aplicación muestra el error y no abre el navegador.

## 4. Pruebas automatizadas

Sin configuración, las pruebas usan el SQL Server local que se detecte y la base `GestorHospital_Pruebas`, que se crea si falta. Para otra base, indícala con `HOSPITAL_SQLSERVER_TEST_CONNECTION_STRING` o con el archivo `sqlserver/conexion_pruebas.txt` (mismo formato que `conexion.txt`). Después:

```powershell
python -m unittest discover -s tests -v
```

Por seguridad, las pruebas se niegan a usar una base cuyo nombre no contenga `prueba` o `test`. Si no hay SQL Server disponible, las pruebas que usan la base se omiten y solo se ejecutan las demás.

## Notas

- `schema.sql` contiene las tablas `doctores`, `pacientes`, `especialidades_hospital`, `doctor_especialidades`, `citas`, `usuarios` y `suspensiones_doctor`. Las fechas usan `DATE` y las marcas de tiempo `DATETIME2` en UTC.
- Las operaciones que validan horarios y escriben se ejecutan en transacciones con un bloqueo de aplicación (`sp_getapplock`), así que dos personas no pueden reservar el mismo horario al mismo tiempo.
- El catálogo institucional está en `src/especialidades.py` y su copia en la tabla `especialidades_hospital`.
