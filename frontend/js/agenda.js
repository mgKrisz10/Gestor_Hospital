// Agenda de citas: la tabla, cancelar y reprogramar (o reagendar) una cita.
//
// El servidor ya filtra qué citas ve cada rol: el doctor solo las de su consultorio.

import { api, enviar } from './api.js';
import { app, esRol, puedeGestionarCitas } from './estado.js';
import { $, boton, crear, esFechaPasada, fila, hora, mostrarEstado, ventana } from './util.js';
import { buscarHorarios } from './disponibilidad.js';
import { cargarAdministrador } from './usuarios.js';

const NOMBRE_ESTADO = { pendiente_reagendar: 'Pendiente de reagendar' };
let citaEnEdicion = null;

export async function cargarAgenda() {
  if (!app.usuario) return;
  try {
    const { citas } = await api('/api/citas');
    const filas = citas.map(filaDeCita);
    if (!filas.length) {
      const vacia = fila(['No hay citas registradas.']);
      vacia.firstChild.colSpan = puedeGestionarCitas() ? 7 : 6;
      filas.push(vacia);
    }
    $('appointments').replaceChildren(...filas);
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

function filaDeCita(c) {
  const tr = fila([`#${c.id}`, c.paciente_nombre, c.doctor_nombre, c.fecha,
                   `${hora(c.inicio)} — ${hora(c.inicio + c.duracion)}`]);
  const estado = crear('td');
  estado.append(crear('span', NOMBRE_ESTADO[c.estado] || c.estado, `state ${c.estado}`));
  tr.append(estado);
  if (puedeGestionarCitas()) tr.append(accionesDeCita(c));
  return tr;
}

function accionesDeCita(c) {
  const td = crear('td');
  if (c.estado === 'programada') {
    const reprogramar = boton('Reprogramar', () => abrirReprogramacion(c));
    reprogramar.style.marginLeft = '5px';
    td.append(reprogramar, boton('Cancelar', () => cancelarCita(c)));
  } else if (c.estado === 'pendiente_reagendar') {  // su médico fue dado de baja
    td.append(boton('Reagendar', () => abrirReprogramacion(c)));
  } else {
    td.textContent = '—';
  }
  return td;
}

async function cancelarCita(c) {
  if (!await ventana('Cancelar cita', `¿Cancelar la cita #${c.id}?`, true)) return;
  try {
    await enviar(`/api/citas/${c.id}/cancelar`);
    await cargarAgenda();
    // Si se está viendo la disponibilidad de ese día, se actualiza para mostrar el espacio libre.
    if (!$('availability-area').hidden && $('date').value === c.fecha) await buscarHorarios();
    if (esRol('administrador')) await cargarAdministrador();
    mostrarEstado(`Cita #${c.id} cancelada.`);
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

// --- Reprogramar -------------------------------------------------------------------------------

async function abrirReprogramacion(c) {
  citaEnEdicion = c.id;
  $('reschedule-id').textContent = `#${c.id}`;
  try {
    // Solo médicos activos que atienden la misma especialidad de la cita.
    const { doctores, especialidad } = await api(`/api/citas/${c.id}/medicos-compatibles`);
    $('reschedule-doctor').replaceChildren(
      ...doctores.map(d => new Option(`${d.nombre} — ${d.especialidades.join(', ')}`, d.id)));
    $('reschedule-doctor').value = doctores.some(d => d.id === c.doctor_id) ? c.doctor_id : (doctores[0]?.id || '');
    if (!doctores.length) {
      await ventana('Sin médicos compatibles', `No hay médicos activos con la especialidad ${especialidad}.`);
      return;
    }
  } catch (e) {
    mostrarEstado(e.message, true);
    return;
  }
  $('reschedule-date').value = c.fecha;
  $('reschedule-time').value = hora(c.inicio);
  $('reschedule-duration').value = String(c.duracion);
  $('reprogram-area').hidden = false;
  $('reprogram-area').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

export function cerrarReprogramacion() {
  $('reprogram-area').hidden = true;
  citaEnEdicion = null;
}

export async function guardarReprogramacion(evento) {
  evento.preventDefault();
  if (citaEnEdicion === null) return;
  if (esFechaPasada($('reschedule-date').value)) {
    await ventana('Fecha anterior', 'No se pueden reprogramar citas para un día anterior a hoy.');
    return;
  }
  const [horas, minutos] = $('reschedule-time').value.split(':').map(Number);
  try {
    const respuesta = await enviar(`/api/citas/${citaEnEdicion}/reprogramar`, {
      doctor_id: $('reschedule-doctor').value,
      fecha: $('reschedule-date').value,
      inicio: horas * 60 + minutos,
      duracion: Number($('reschedule-duration').value),
    });
    cerrarReprogramacion();
    await cargarAgenda();
    await buscarHorarios();
    if (esRol('administrador')) await cargarAdministrador();
    mostrarEstado(respuesta.confirmacion || 'Cita reprogramada.');
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}
