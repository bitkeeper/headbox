<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Profile list of the eq editor (headbox PEQ_PLAN.md phase 3): a black display with a row per
  profile, the profile the preset is based on lit (with an amber mark when the values differ).
  - tap: `onpick` (load, or store into / delete when armed); in store mode a `new` row at the end
  - long press (touch) or double click (mouse): `onrename`. A long press doesn't pick; with the
    mouse the first click of a double click does (it loads the profile, as a tap does)
  - scrolls by swiping when the rows don't fit; a touch that moves never becomes a long press
  - a tag shows whether a profile is a parametric or a graphic EQ
  - `confirm`: what is lost by the second press of geq, instead of the status line
  - import mode (the autoeq search, phase 4, started with the autoeq button of the editor): the
    search results instead of the profiles, tap: `onimport`, and in the status line the date of
    the cached list with `refresh`
-->
<script lang="ts">
  import { AUTOEQ_MIN_QUERY, autoEqSource, type AutoEqResult, type PeqProfileInfo } from '../lib/peq';

  let {
    profiles,
    current,
    changed,
    mode,
    confirm = null,
    autoeq,
    onpick,
    onrename,
    onimport,
    onrefresh,
    holdMs = 500,
  }: {
    profiles: PeqProfileInfo[];
    /** id of the profile the preset is based on */
    current: string | null;
    /** the values differ from the current profile */
    changed: boolean;
    mode: 'load' | 'store' | 'delete' | 'import';
    /** geq is pressed once: what the second press does */
    confirm?: string | null;
    /** the autoeq search: its results, the search text typed, the list date, busy, a message */
    autoeq: { results: AutoEqResult[]; typed: string; listDate: string | null; busy: boolean; message: string | null };
    /** a profile id, or 'new' in store mode */
    onpick: (id: string) => void;
    onrename: (id: string) => void;
    /** the path of an autoeq result */
    onimport: (path: string) => void;
    onrefresh: () => void;
    holdMs?: number;
  } = $props();

  /** letters and digits typed, the backend searches from AUTOEQ_MIN_QUERY */
  const typedLength = $derived(autoeq.typed.replace(/[^a-z0-9]/gi, '').length);

  const importStatus = $derived(
    autoeq.busy
      ? 'busy …'
      : autoeq.message
        ? autoeq.message
        : typedLength < AUTOEQ_MIN_QUERY
          ? `type at least ${AUTOEQ_MIN_QUERY} characters`
          : autoeq.results.length === 0
            ? 'nothing found'
            : `${autoeq.results.length} results · tap: import`,
  );

  const status = $derived(
    confirm
      ? { left: confirm, right: 'geq again: ok' }
      : mode === 'store'
      ? { left: 'store · tap a profile or new', right: 'store again: cancel' }
      : mode === 'delete'
        ? { left: 'delete · tap a profile', right: 'delete again: cancel' }
        : mode === 'import'
          ? { left: importStatus, right: autoeq.listDate ? `list of ${autoeq.listDate}` : '' }
          : { left: autoeq.message ?? 'tap: load', right: 'hold: rename' },
  );

  /** long press and double click on a row, native listeners like the knob (no delegation) */
  function hold(node: HTMLElement, rename: () => void) {
    let timer: ReturnType<typeof setTimeout> | null = null;
    let start: { x: number; y: number } | null = null;
    let held = false;

    const cancel = () => {
      if (timer) clearTimeout(timer);
      timer = null;
      start = null;
    };
    function touchstarted(e: TouchEvent) {
      held = false;
      start = { x: e.touches[0].clientX, y: e.touches[0].clientY };
      timer = setTimeout(() => {
        timer = null;
        held = true;
        node.classList.add('held');
      }, holdMs);
    }
    function touchmoved(e: TouchEvent) {
      // scrolling the list: 8 px like the knob
      if (start && Math.hypot(e.touches[0].clientX - start.x, e.touches[0].clientY - start.y) > 8) cancel();
    }
    function touchended(e: TouchEvent) {
      cancel();
      if (!held) return;
      held = false;
      node.classList.remove('held');
      // no click (pick) after a long press
      e.preventDefault();
      rename();
    }
    function dblclicked(e: MouseEvent) {
      e.preventDefault();
      rename();
    }
    const contextmenued = (e: Event) => e.preventDefault();

    node.addEventListener('touchstart', touchstarted, { passive: true });
    node.addEventListener('touchmove', touchmoved, { passive: true });
    node.addEventListener('touchend', touchended);
    node.addEventListener('touchcancel', cancel);
    node.addEventListener('dblclick', dblclicked);
    node.addEventListener('contextmenu', contextmenued);
    return {
      update(next: () => void) {
        rename = next;
      },
      destroy() {
        cancel();
        node.removeEventListener('touchstart', touchstarted);
        node.removeEventListener('touchmove', touchmoved);
        node.removeEventListener('touchend', touchended);
        node.removeEventListener('touchcancel', cancel);
        node.removeEventListener('dblclick', dblclicked);
        node.removeEventListener('contextmenu', contextmenued);
      },
    };
  }

  const verb = $derived(mode === 'store' ? 'store into' : mode === 'delete' ? 'delete' : 'load');
</script>

<div class="EqProfileList scroll-area" class:armed={mode === 'store' || mode === 'delete'}>
  <div class="EqProfileList-status">
    <span class="EqProfileList-mode" class:message={confirm !== null || (autoeq.message !== null && !autoeq.busy)} title={status.left}>{status.left}</span>
    <span class="EqProfileList-right">
      {status.right}
      {#if mode === 'import'}
        <button class="EqProfileList-refresh" aria-label="download the autoeq list again" onclick={onrefresh}>refresh</button>
      {/if}
    </span>
  </div>
  {#if mode === 'import'}
    {#each autoeq.results as result (result.path)}
      <button class="EqProfileList-row" aria-label="import {result.model}" onclick={() => onimport(result.path)}>
        <span class="EqProfileList-led"></span>
        <span class="EqProfileList-name">{result.model}</span>
        <span class="EqProfileList-source EqProfileList-rig" title="{result.source} · {result.rig}">{autoEqSource(result)}</span>
      </button>
    {/each}
  {:else}
  {#each profiles as profile (profile.id)}
    {@const isCurrent = profile.id === current}
    <button
      class="EqProfileList-row"
      class:current={isCurrent && mode === 'load'}
      aria-label="{verb} {profile.name}"
      onclick={() => onpick(profile.id)}
      use:hold={() => onrename(profile.id)}
    >
      <span class="EqProfileList-led" class:on={isCurrent || mode !== 'load'}></span>
      <span class="EqProfileList-name">{profile.name}</span>
      {#if isCurrent && changed && mode === 'load'}
        <span class="EqProfileList-changed"><span class="mark-amber on"></span>changed</span>
      {/if}
      <span class="EqProfileList-source">{profile.source}</span>
      <span class="EqProfileList-tag" class:geq={profile.mode === 'geq'}>{profile.mode}</span>
    </button>
  {/each}
  {#if mode === 'store'}
    <button class="EqProfileList-row EqProfileList-new" aria-label="store as a new profile" onclick={() => onpick('new')}>
      <span class="EqProfileList-led on"></span>
      <span class="EqProfileList-name">+ new</span>
    </button>
  {/if}
  {#if profiles.length === 0 && mode !== 'store'}
    <div class="EqProfileList-empty">no profiles · store or autoeq makes one</div>
  {/if}
  {/if}
</div>

<style>
  .EqProfileList {
    box-sizing: border-box;
    padding: 4px 8px 8px 8px;
    border-radius: 6px;
    background: #0a0c0e;
    box-shadow: inset 0 2px 8px rgba(0, 0, 0, 0.8);
    display: flex;
    flex-direction: column;
    gap: 1px;
    overflow-y: auto;
    text-align: left;
    color: white;
    font-weight: bold;
    text-transform: uppercase;
  }

  .EqProfileList-status {
    flex: none;
    height: 22px;
    padding: 0 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11px;
    color: #8796a3;
  }

  .armed .EqProfileList-mode,
  .EqProfileList-mode.message {
    color: #ff9a8f;
  }

  /* a long message is cut, its whole text in the title */
  .EqProfileList-mode {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  .EqProfileList-right {
    flex: none;
    padding-left: 10px;
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .EqProfileList-refresh {
    padding: 1px 8px;
    border: 1px solid #4f5a63;
    border-radius: 9px;
    background: #1b2228;
    color: #bdc9d7;
    font: inherit;
    text-transform: uppercase;
    cursor: pointer;
  }

  /* source · rig of a result: as much as fits */
  .EqProfileList-rig {
    max-width: 45%;
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  /* led and text like the Led of the other views */
  .EqProfileList-row {
    flex: none;
    display: flex;
    align-items: center;
    gap: 5px;
    width: 100%;
    height: 32px;
    padding: 0 10px;
    border: 0;
    border-radius: 4px;
    background: transparent;
    color: white;
    font: inherit;
    font-size: small;
    font-weight: bold;
    text-transform: uppercase;
    text-align: left;
    cursor: pointer;
    /* no text selection or callout on a long press */
    user-select: none;
    -webkit-user-select: none;
    -webkit-touch-callout: none;
  }

  .EqProfileList-row.current {
    background: #1e2a33;
  }

  /* long press reached: releasing renames */
  .EqProfileList-row:global(.held) {
    background: #34424d;
  }

  .EqProfileList-new {
    border: 1px dashed #6b7b88;
  }

  /* the led images of Led, same size */
  .EqProfileList-led {
    flex: none;
    width: 12px;
    height: 12px;
    background: url('/images/ledredoff_s.png') no-repeat left center / 60%;
  }

  .EqProfileList-led.on {
    background-image: url('/images/ledred_s.png');
  }

  .EqProfileList-name {
    flex: 1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .EqProfileList-changed {
    flex: none;
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    color: #ffc46b;
  }

  .EqProfileList-source {
    flex: none;
    padding-left: 8px;
    text-align: right;
    font-size: 11px;
    color: #8796a3;
  }

  .EqProfileList-tag {
    flex: none;
    margin-left: 5px;
    padding: 0 7px;
    border: 1px solid currentColor;
    border-radius: 9px;
    font-size: 11px;
    color: #8796a3;
  }

  .EqProfileList-tag.geq {
    color: white;
  }

  .EqProfileList-empty {
    padding: 20px 10px;
    font-size: 12px;
    color: #8796a3;
  }
</style>
