// Buscar horarios libres y registrar una cita (recepción y administración).
//
// Flujo: elegir médico, especialidad, fecha y duración -> "Buscar espacios libres"
// -> pulsar un horario -> llenar o elegir paciente -> "Confirmar cita".

import { api, enviar } from './api.js';
import { app, esRol, puedeGestionarCitas } from './estado.js';
import { $, crear, esFechaPasada, hora, llenarSelect, mostrarEstado, ventana } from './util.js';
import { cargarAgenda } from './agenda.js';
import { cargarPacientes } from './pacientes.js';
import { cargarAdministrador } from './usuarios.js';

let horarioElegido = null;  // minuto de inicio del horario pulsado

// --- Médicos y especialidades -------------------------------------------------------------

export async function cargarDoctores() {
  const { doctores } = await api('/api/doctores');
  app.doctores = doctores;
  const opciones = doctores.map(d => [`${d.nombre} — ${d.especialidad}`, d.id]);
  llenarSelect($('doctor'), opciones);
  if (esRol('doctor')) $('doctor').value = app.usuario.doctor_id;
  llenarSelect($('reschedule-doctor'), opciones);
  llenarSelect($('account-doctor'), opciones, 'Seleccionar');
  actualizarEspecialidades();
  limpiarSeleccion();
}

/** Especialidades que atiende el médico elegido. */
export function actualizarEspecialidades() {
  const medico = app.doctores.find(d => d.id === $('doctor').value) || app.doctores[0];
  const especialidades = medico?.especialidades || [medico?.especialidad].filter(Boolean);
  llenarSelect($('appointment-specialty'), especialidades.map(e => [e, e]));
}

// --- Buscar horarios -------------------------------------------------------------------------

export function limpiarSeleccion() {
  horarioElegido = null;
  $('chosen').textContent = 'Ninguna';
  $('book').disabled = true;
  $('slots').replaceChildren(crear('p', 'Busca los horarios de un médico.', 'empty'));
  $('occupied').textContent = 'Sin consulta todavía';
  $('counter').textContent = '—';
}

export async function buscarHorarios() {
  limpiarSeleccion();
  if (!$('date').value || !$('doctor').value) {
    mostrarEstado('Selecciona un médico y una fecha.', true);
    return;
  }
  if (esFechaPasada($('date').value)) {
    mostrarEstado('No se pueden agendar citas para fechas anteriores a hoy.', true);
    await ventana('Fecha anterior', 'Para registrar una cita, selecciona el día de hoy o una fecha posterior.');
    return;
  }
  const consulta = new URLSearchParams({
    doctor: $('doctor').value, fecha: $('date').value, duracion: $('duration').value,
  });
  try {
    const datos = await api(`/api/disponibilidad?${consulta}`);
    $('counter').textContent = `${datos.intervalos.length} libres`;
    $('slots').replaceChildren(...datos.intervalos.map(botonDeHorario));
    if (!datos.intervalos.length) await avisarSinHorarios();

    const ocupados = datos.citas_ocupadas.map(c => crear('span', `${hora(c.inicio)} — ${hora(c.fin)}`));
    $('occupied').replaceChildren(...ocupados);
    if (!ocupados.length) $('occupied').textContent = 'No hay citas ocupadas para este médico y fecha.';
    mostrarEstado(`Horarios del ${$('date').value}.`);
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

function botonDeHorario(intervalo) {
  const b = crear('button', '', 'slot');
  b.type = 'button';
  b.setAttribute('aria-pressed', 'false');
  b.append(crear('strong', hora(intervalo.inicio)), crear('small', `hasta ${hora(intervalo.fin)}`));
  if (!puedeGestionarCitas()) {  // solo consulta
    b.classList.add('readonly');
    b.disabled = true;
    return b;
  }
  b.addEventListener('click', () => {
    horarioElegido = intervalo.inicio;
    document.querySelectorAll('#slots .slot').forEach(otro => otro.setAttribute('aria-pressed', 'false'));
    b.setAttribute('aria-pressed', 'true');
    $('chosen').textContent = `${hora(intervalo.inicio)} — ${hora(intervalo.fin)}`;
    $('book').disabled = false;
  });
  return b;
}

async function avisarSinHorarios() {
  $('slots').textContent = 'No hay horarios disponibles.';
  await ventana('Médico no disponible',
    'Todos los horarios que cumplen con esa duración están ocupados. Cancela una cita para liberar un espacio.');
}

// --- Paciente de la cita -----------------------------------------------------------------------

/** Paciente de la cuenta de prueba «paciente», para la casilla «Asociar a la cuenta paciente». */
export async function cargarPacienteDemo() {
  try {
    app.pacienteDemoId = (await api('/api/paciente-demo')).paciente.id;
  } catch {
    app.pacienteDemoId = null;
    $('demo-patient').disabled = true;
  }
}

export function alternarPacienteDemo() {
  const marcado = $('demo-patient').checked;
  $('existing-patient').disabled = marcado;
  if (marcado) {
    $('existing-patient').value = '';
    $('patient').value = 'Paciente Demo';
  } else {
    $('patient').value = '';
  }
  mostrarPacienteElegido();
}

/** Si se eligió un paciente registrado, muestra sus datos y bloquea los campos. */
export function mostrarPacienteElegido() {
  const demo = $('demo-patient').checked;
  const id = demo ? app.pacienteDemoId : Number($('existing-patient').value);
  const paciente = app.pacientes.find(p => p.id === id);
  for (const campo of ['patient', 'phone', 'email']) $(campo).disabled = Boolean(demo || paciente);
  if (paciente) {
    $('patient').value = paciente.nombre;
    $('phone').value = paciente.telefono;
    $('email').value = paciente.correo;
  } else if (!demo) {
    $('patient').value = $('phone').value = $('email').value = '';
  }
}

// --- Registrar la cita ---------------------------------------------------------------------------

export async function registrarCita() {
  if (horarioElegido === null) return;
  $('book').disabled = true;
  try {
    const cita = {
      doctor_id: $('doctor').value,
      especialidad: $('appointment-specialty').value,
      fecha: $('date').value,
      inicio: horarioElegido,
      duracion: Number($('duration').value),
      paciente_nombre: $('patient').value,
      paciente_telefono: $('phone').value,
      paciente_correo: $('email').value,
    };
    if ($('demo-patient').checked) cita.paciente_id = app.pacienteDemoId;
    else if ($('existing-patient').value) cita.paciente_id = Number($('existing-patient').value);

    const respuesta = await enviar('/api/citas', cita);
    $('demo-patient').checked = false;
    alternarPacienteDemo();
    await cargarPacientes();
    await cargarAgenda();
    await buscarHorarios();
    mostrarEstado(`${respuesta.confirmacion || `Cita #${respuesta.id} registrada.`} Clave: ${respuesta.clave_paciente}`);
    if (esRol('administrador')) await cargarAdministrador();
  } catch (e) {
    mostrarEstado(e.message, true);
    await ventana('No se pudo agendar la cita', e.message);
    await buscarHorarios();
  } finally {
    $('book').disabled = horarioElegido === null;
  }
}
