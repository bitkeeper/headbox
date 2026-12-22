// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Provides all functions to send a socket.io message to the backend.
 * Same names and events as the React app (sockets/emit.tsx).
 */
import { socket } from './socket';
import type { HeadboxState, StateKey, UiLayout } from './state.svelte';
import type { PeqBand, PeqMode } from '../peq';

export function send<K extends StateKey>(key: K, value: HeadboxState[K]) {
  (socket.emit as (event: K, value: HeadboxState[K]) => void)(key, value);
}

// system config
export const setMute = (value: boolean) => send('mute_enabled', value);
export const setVolumeLevel = (value: number) => send('volume_level', value);

export const setSourceSelection = (value: string) => send('source_selection', value);
export const setPresetSelection = (value: number) => send('preset_selection', value);
export const setPresetStore = (value: boolean) => send('preset_store', value);

export const setBalanceLevel = (value: number) => send('balance_level', value);
export const setBalanceEnable = (value: boolean) => send('balance_enabled', value);

export const setUiLayout = (value: UiLayout) => send('ui_layout', value);

// preset config
export const setMono = (value: boolean) => send('mono', value);
export const setPhaseInvert = (value: boolean) => send('phase_invert', value);

export const setGainEnable = (value: boolean) => send('gain_enabled', value);
export const setGainLevel = (value: number) => send('gain_level', value);

export const setMsEnable = (value: boolean) => send('ms_enabled', value);
export const setMsWidth = (value: number) => send('ms_width', value);

export const setCrossfeedEnable = (value: boolean) => send('crossfeed_enabled', value);
// backend ignores the value and cycles to the next selection
export const setCrossfeedSelection = (value: number) => send('crossfeed_selection', value);
export const setCrossfeedFeedback = (value: number) => send('crossfeed_feedback', value);

export const setRoomEnable = (value: boolean) => send('room_enabled', value);
// backend ignores the value and cycles to the next selection
export const setRoomSelection = (value: number) => send('room_selection', value);

export const setPeqEnable = (value: boolean) => send('peq_enabled', value);
// 'geq' may need a second press (peq_mode_confirm), 'peq' while parametric cancels that
export const setPeqMode = (value: PeqMode) => send('peq_mode', value);
// always the whole list of bands
export const setPeqBands = (value: PeqBand[]) => send('peq_bands', value);
export const setPeqGain = (value: number) => send('peq_gain', value);
// load a profile, or store into / delete it when armed; 'new' stores as a new profile
export const setPeqProfile = (value: string) => send('peq_profile', value);
export const setPeqProfileStore = (value: boolean) => send('peq_profile_store', value);
export const setPeqProfileDelete = (value: boolean) => send('peq_profile_delete', value);
export const renamePeqProfile = (id: string, name: string) => socket.emit('peq_profile_rename', { id, name });
// autoeq: the answers only come to this ui (autoEq in state.svelte.ts)
export const searchAutoEq = (query: string) => socket.emit('peq_autoeq_search', query);
export const refreshAutoEq = (query: string) => socket.emit('peq_autoeq_refresh', query);
export const importAutoEq = (path: string) => socket.emit('peq_autoeq_import', path);
export const uploadAutoEq = (fileName: string, text: string) => socket.emit('peq_autoeq_upload', { file_name: fileName, text });

export const setTargetEnable = (value: boolean) => send('target_enabled', value);
// backend ignores the value and cycles to the next selection
export const setTargetSelection = (value: number) => send('target_selection', value);
