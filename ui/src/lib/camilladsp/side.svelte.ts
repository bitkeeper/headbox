// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import type { LevelsSide } from './levels.svelte';

/**
 * Which levels the level views show: in (capture) or out (playback). Local to this ui, not a
 * backend setting. Kept here and not in the view, so the choice survives a layout switch, which
 * remounts the view (docs/LAYOUT_TOGGLE_PLAN.md §9).
 */
export const levelsSide = $state<{ side: LevelsSide }>({ side: 'playback' });
