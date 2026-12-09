-- Esquema de MedAgenda para Microsoft SQL Server 2019 o posterior.
-- Crear antes una base vacía (por ejemplo: CREATE DATABASE GestorHospital;).
-- Script reejecutable: crea solo lo que falta y nunca borra tablas ni datos.
-- La aplicación lo ejecuta al iniciar; también puede abrirse en SSMS.

IF OBJECT_ID(N'dbo.doctores', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.doctores (
  id NVARCHAR(12) NOT NULL CONSTRAINT PK_doctores PRIMARY KEY,
  nombre NVARCHAR(120) NOT NULL,
  especialidad NVARCHAR(100) NOT NULL,
  activo BIT NOT NULL CONSTRAINT DF_doctores_activo DEFAULT 1
 );
END
GO

IF OBJECT_ID(N'dbo.pacientes', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.pacientes (
  id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_pacientes PRIMARY KEY,
  nombre NVARCHAR(120) NOT NULL,
  telefono NVARCHAR(30) NOT NULL,
  correo NVARCHAR(254) NOT NULL CONSTRAINT DF_pacientes_correo DEFAULT N''
 );
END
GO

IF OBJECT_ID(N'dbo.especialidades_hospital', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.especialidades_hospital (
  nombre NVARCHAR(100) NOT NULL CONSTRAINT PK_especialidades_hospital PRIMARY KEY
 );
END
GO

-- Sin clave foránea al catálogo: se conservan especialidades históricas
-- de médicos dados de alta antes de cerrar el catálogo.
IF OBJECT_ID(N'dbo.doctor_especialidades', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.doctor_especialidades (
  doctor_id NVARCHAR(12) NOT NULL CONSTRAINT FK_doctor_especialidades_doctor REFERENCES dbo.doctores(id),
  especialidad NVARCHAR(100) NOT NULL,
  CONSTRAINT PK_doctor_especialidades PRIMARY KEY (doctor_id, especialidad)
 );
END
GO

-- inicio y duracion se guardan en minutos desde las 00:00 (480 = 08:00).
IF OBJECT_ID(N'dbo.citas', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.citas (
  id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_citas PRIMARY KEY,
  doctor_id NVARCHAR(12) NOT NULL CONSTRAINT FK_citas_doctor REFERENCES dbo.doctores(id),
  paciente_id INT NOT NULL CONSTRAINT FK_citas_paciente REFERENCES dbo.pacientes(id),
  fecha DATE NOT NULL,
  inicio INT NOT NULL,
  duracion INT NOT NULL,
  estado NVARCHAR(24) NOT NULL CONSTRAINT DF_citas_estado DEFAULT N'programada',
  cancelacion_motivo NVARCHAR(250) NOT NULL CONSTRAINT DF_citas_cancelacion DEFAULT N'',
  especialidad NVARCHAR(100) NOT NULL CONSTRAINT DF_citas_especialidad DEFAULT N'',
  CONSTRAINT CK_citas_estado CHECK (estado IN (N'programada', N'cancelada', N'pendiente_reagendar')),
  CONSTRAINT CK_citas_horario CHECK (inicio >= 0 AND duracion > 0)
 );
END
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_citas_agenda' AND object_id = OBJECT_ID(N'dbo.citas'))
 CREATE INDEX idx_citas_agenda ON dbo.citas(doctor_id, fecha, estado, inicio);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'idx_citas_paciente' AND object_id = OBJECT_ID(N'dbo.citas'))
 CREATE INDEX idx_citas_paciente ON dbo.citas(paciente_id, fecha, estado, inicio);
GO

-- Las contraseñas se guardan como PBKDF2-HMAC-SHA256 con sal, nunca en texto.
IF OBJECT_ID(N'dbo.usuarios', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.usuarios (
  id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_usuarios PRIMARY KEY,
  usuario NVARCHAR(40) NOT NULL CONSTRAINT UQ_usuarios_usuario UNIQUE,
  nombre NVARCHAR(100) NOT NULL,
  rol NVARCHAR(20) NOT NULL,
  salt VARBINARY(128) NOT NULL,
  password_hash VARBINARY(128) NOT NULL,
  doctor_id NVARCHAR(12) NULL CONSTRAINT FK_usuarios_doctor REFERENCES dbo.doctores(id),
  paciente_id INT NULL CONSTRAINT FK_usuarios_paciente REFERENCES dbo.pacientes(id),
  activo BIT NOT NULL CONSTRAINT DF_usuarios_activo DEFAULT 1,
  CONSTRAINT CK_usuarios_rol CHECK (rol IN (N'administrador', N'doctor', N'paciente', N'recepcion'))
 );
END
GO

-- Cuentas desactivadas por la baja de un médico, para reactivar solo esas.
IF OBJECT_ID(N'dbo.suspensiones_doctor', N'U') IS NULL
BEGIN
 CREATE TABLE dbo.suspensiones_doctor (
  doctor_id NVARCHAR(12) NOT NULL CONSTRAINT FK_suspensiones_doctor REFERENCES dbo.doctores(id),
  usuario_id INT NOT NULL,
  CONSTRAINT PK_suspensiones_doctor PRIMARY KEY (doctor_id, usuario_id)
 );
END
GO
