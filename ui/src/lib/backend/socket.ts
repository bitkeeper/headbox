// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Creates the socket.io socket and binds the state event handlers.
 */
import { io, type Socket } from 'socket.io-client';
import { hb, connection, cdsp, preset, peq, autoEq, labels, about, stateKeys, type CdspStatus, type HeadboxState, type SourceInfo, type StateKey } from './state.svelte';
import type { AutoEqResults, PeqProfile, PeqProfiles } from '../peq';
import { setCdspLocation } from '../camilladsp/config.svelte';
import { defaultMeterFps, setMeterFps } from '../meterfps.svelte';
import { onBackendId } from './restart';

/** one event per state key, same payload type in both directions */
type StateEvents = { [K in StateKey]: (value: HeadboxState[K]) => void };

/** backend -> ui only: read-only info, not part of hb */
type InfoEvents = {
  /** redraws per second of the level meters, 0: off; sent before cdsp_location */
  meter_fps: (value: unknown) => void;
  /** CamillaDSP websocket location {host, port}, validated by the camilladsp module */
  cdsp_location: (value: unknown) => void;
  cdsp_status: (value: CdspStatus) => void;
  preset_dirty: (value: boolean) => void;
  /** led labels of the crossfeed and room views */
  crossfeed_labels: (value: string[]) => void;
  room_labels: (value: string[]) => void;
  /** per room: true when its files are missing on the device (not downloaded yet) */
  room_missing: (value: boolean[]) => void;
  /** id and label of the sources this installation supports */
  sources: (value: SourceInfo[]) => void;
  /** whether a pc is there while the USB gadget's source plays (the gadget isn't suspended) */
  source_status: (value: Record<string, boolean>) => void;
  /** the headbox version of the backend */
  version: (value: string) => void;
  /** a new id at every start of the backend: another one on a reconnect reloads the page */
  backend_id: (value: string) => void;
  /** band types and the eq profiles (without values) */
  peq_profiles: (value: PeqProfiles) => void;
  /** the eq profile the preset is based on, with its values; null: none */
  peq_profile_ref: (value: PeqProfile | null) => void;
  /** id of the profile this ui just stored as new (or imported) */
  peq_profile_created: (value: string) => void;
  /** autoeq search results of this ui */
  peq_autoeq_results: (value: AutoEqResults) => void;
  /** autoeq error, or the values changed to fit after an import */
  peq_autoeq_message: (value: string) => void;
};

/** ui -> backend only: actions that are not a state key */
type ActionEvents = {
  peq_profile_rename: (value: { id: string; name: string }) => void;
  /** search text */
  peq_autoeq_search: (value: string) => void;
  /** download the list again, then search with this text */
  peq_autoeq_refresh: (value: string) => void;
  /** path of a result */
  peq_autoeq_import: (value: string) => void;
  /** a ParametricEQ file (Equalizer APO format) chosen on a pc */
  peq_autoeq_upload: (value: { file_name: string; text: string }) => void;
};

const options = { path: '/ws/socket.io', autoConnect: false };
const url = import.meta.env.VITE_BACKEND_URL;

// No url: connect to the origin the page is served from (headbox backend in
// production, the vite dev server proxy during development).
export const socket: Socket<StateEvents & InfoEvents, StateEvents & ActionEvents> = url ? io(url, options) : io(options);

function bindState<K extends StateKey>(key: K) {
  const handler = (value: HeadboxState[K]) => {
    hb[key] = value;
  };
  (socket.on as (event: K, listener: typeof handler) => void)(key, handler);
}

let initialized = false;

export function initSocket() {
  if (initialized) return;
  initialized = true;

  // Handlers must be registered before connect: the backend pushes the
  // complete state from its connect handler.
  for (const key of stateKeys) {
    bindState(key);
  }
  socket.on('meter_fps', setMeterFps);
  socket.on('cdsp_location', (value) => {
    defaultMeterFps(); // an older backend sent no meter_fps
    setCdspLocation(value);
  });
  socket.on('cdsp_status', (status) => (cdsp.status = status));
  socket.on('preset_dirty', (dirty) => (preset.dirty = dirty));
  socket.on('crossfeed_labels', (value) => (labels.crossfeed = value));
  socket.on('room_labels', (value) => (labels.room = value));
  socket.on('room_missing', (value) => (labels.roomMissing = value));
  socket.on('sources', (value) => (labels.sources = value));
  socket.on('source_status', (value) => (labels.sourceStatus = value));
  socket.on('version', (value) => (about.version = value));
  // first event on connect: after a backend restart the page reloads, so it runs the deployed build
  socket.on('backend_id', onBackendId);
  socket.on('peq_profiles', (info) => {
    peq.types = info.types;
    peq.profiles = info.profiles;
  });
  socket.on('peq_profile_ref', (profile) => (peq.ref = profile));
  socket.on('peq_profile_created', (id) => {
    peq.created = id;
    autoEq.busy = false;
  });
  socket.on('peq_autoeq_results', (value) => {
    autoEq.results = value.results;
    autoEq.query = value.query;
    autoEq.listDate = value.list_date;
    autoEq.message = null;
    autoEq.busy = false;
  });
  socket.on('peq_autoeq_message', (message) => {
    autoEq.message = message;
    autoEq.busy = false;
  });
  socket.on('connect', () => (connection.connected = true));
  socket.on('disconnect', () => {
    connection.connected = false;
    // without the backend the camilladsp status is unknown, show it as offline
    cdsp.status = 'offline';
  });
  socket.on('connect_error', (err) => console.warn('socket.io connect error:', err.message));

  socket.connect();
}

// avoid duplicate connections when vite hot-reloads this module
import.meta.hot?.dispose(() => {
  socket.disconnect();
});
