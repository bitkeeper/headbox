// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Direct, read-only monitoring connection to CamillaDSP (docs/VU_METER_PLAN.md).
 * Views and components import from here.
 */
export { levels, FLOOR, LevelsStore, type LevelsSource, type LevelsSide, type SideLevels } from './levels.svelte';
export { levelsSide } from './side.svelte';
export { cdspConfig, cdspUrl, setCdspLocation, type CdspLocation } from './config.svelte';
export { CdspConnection, type CdspStatus } from './connection.svelte';
export { CdspError } from './protocol';
export { PeakHold, type PeakHoldOptions } from './peakhold';
