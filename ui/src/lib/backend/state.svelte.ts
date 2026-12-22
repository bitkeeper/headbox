// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Application state, mirrored from the headbox backend via socket.io.
 * Replaces the React SocketContext/SocketProvider.
 *
 * Every key is also a socket.io event name: the backend emits `key` with the
 * new value, and the UI emits `key` to request a change (see emit.ts).
 */
import type { AutoEqResult, PeqBand, PeqMode, PeqProfile, PeqProfileInfo, PeqType } from '../peq';

export type HeadboxState = {
  // preset
  mono: boolean;
  phase_invert: boolean;
  gain_enabled: boolean;
  gain_level: number;
  ms_enabled: boolean;
  ms_width: number;
  crossfeed_enabled: boolean;
  crossfeed_selection: number;
  crossfeed_feedback: number;
  target_enabled: boolean;
  target_selection: number;
  room_enabled: boolean;
  room_selection: number;
  peq_enabled: boolean;
  /** parametric or graphic EQ. Sent: the mode asked for, the backend may wait for a second press first */
  peq_mode: PeqMode;
  /** the 10 bands, empty until the backend pushes them */
  peq_bands: PeqBand[];
  /** preamp in dB */
  peq_gain: number;
  /** id of the profile the band values are based on, null: none. Sent: a profile id to load
      (store into / delete when armed) or 'new' to store as a new profile */
  peq_profile: string | null;

  // system
  volume_level: number;
  mute_enabled: boolean;
  /** id of the selected source in sources.yml, '' when there is none */
  source_selection: string;
  /** null until a preset is chosen (backend default) */
  preset_selection: number | null;
  preset_store: boolean;
  /** armed: the next peq_profile stores into / deletes that profile */
  peq_profile_store: boolean;
  peq_profile_delete: boolean;
  /** waiting for the second press of geq: it starts flat, the current bands are lost (backend -> ui only) */
  peq_mode_confirm: boolean;
  balance_level: number;
  balance_enabled: boolean;
  /** layout of the main page (docs/LAYOUT_TOGGLE_PLAN.md), switched by a tap on the version label */
  ui_layout: UiLayout;
};

/** classic: the original layout with led bars; meters: wide vu meters on top of half height boxes */
export type UiLayout = 'classic' | 'meters';

export type StateKey = keyof HeadboxState;

/** initial values until the backend pushes its state on connect */
const defaults: HeadboxState = {
  mono: false,
  phase_invert: false,
  gain_enabled: false,
  gain_level: 0,
  ms_enabled: false,
  ms_width: 0,
  crossfeed_enabled: false,
  crossfeed_selection: 0,
  crossfeed_feedback: 0,
  target_enabled: false,
  target_selection: 0,
  room_enabled: false,
  room_selection: 0,
  peq_enabled: false,
  peq_mode: 'peq',
  peq_bands: [],
  peq_gain: 0,
  peq_profile: null,

  volume_level: -60,
  mute_enabled: false,
  source_selection: '',
  preset_selection: 0,
  preset_store: false,
  peq_profile_store: false,
  peq_profile_delete: false,
  peq_mode_confirm: false,
  balance_level: 0,
  balance_enabled: false,
  ui_layout: 'classic',
};

export const stateKeys = Object.keys(defaults) as StateKey[];

export const hb = $state<HeadboxState>({ ...defaults });

export const connection = $state({ connected: false });

/**
 * CamillaDSP status as seen by the backend (event 'cdsp_status', backend -> ui only):
 * offline: no connection, inactive: another config than the headbox one is active,
 * active: the headbox config is active and the settings are applied.
 */
export type CdspStatus = 'offline' | 'inactive' | 'active';

export const cdsp = $state<{ status: CdspStatus }>({ status: 'offline' });

/** current settings differ from the selected preset (event 'preset_dirty', backend -> ui only) */
export const preset = $state({ dirty: false });

/** a source of the source view (event 'sources'): its id in sources.yml and its label */
export type SourceInfo = { id: string; label: string };

/**
 * Led labels of the crossfeed and room views, one per entry of config/crossfeed.yml and
 * config/rooms.yml (events 'crossfeed_labels' and 'room_labels', backend -> ui only).
 * roomMissing: per room, true when its files are missing on the device (event 'room_missing')
 * sources: id and label of the sources this installation supports, in the order of sources.yml
 * (event 'sources'); the source view shows only those
 * sourceStatus: per source id whether it can play now (event 'source_status'): its device is there
 * and, for the USB gadget, a pc too. false: the led of the selected source is orange (device off or
 * unplugged, cable pulled, pc asleep); the source plays by itself when it's back. A missing id: true
 */
export const labels = $state<{
  crossfeed: string[];
  room: string[];
  roomMissing: boolean[];
  sources: SourceInfo[];
  sourceStatus: Record<string, boolean>;
}>({
  crossfeed: [],
  room: [],
  roomMissing: [],
  sources: [],
  sourceStatus: {},
});

/** the headbox version of the backend (event 'version', backend -> ui only), empty until received */
export const about = $state({ version: '' });

/**
 * Parametric EQ, backend -> ui only:
 * - types: the band types (event 'peq_profiles'), null until received
 * - profiles: the profile list without values (event 'peq_profiles')
 * - ref: the profile the preset is based on, with its values (event 'peq_profile_ref'), null: none
 * - created: id of a profile this ui just stored as new (event 'peq_profile_created'), the editor
 *   offers to name it and clears it
 * and whether the eq editor is open (local to this ui, not a backend setting).
 */
export const peq = $state<{
  types: PeqType[] | null;
  profiles: PeqProfileInfo[];
  ref: PeqProfile | null;
  created: string | null;
  editorOpen: boolean;
}>({ types: null, profiles: [], ref: null, created: null, editorOpen: false });

/**
 * AutoEq search of this ui (backend -> this client only):
 * - results, query, listDate: the last results (event 'peq_autoeq_results')
 * - message: an error, or the values changed to fit after an import (event 'peq_autoeq_message')
 * - busy: a search, refresh or import is sent and not answered yet (set by the editor)
 */
export const autoEq = $state<{
  results: AutoEqResult[];
  query: string;
  listDate: string | null;
  message: string | null;
  busy: boolean;
}>({ results: [], query: '', listDate: null, message: null, busy: false });
