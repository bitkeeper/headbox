<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Enter a value of the eq editor exactly, shown at the top of the editor so the on screen keyboard
  of the browser doesn't cover it:
  - a number (long press or double click on a knob): Enter (or ok) applies the value, clamped to
    the range and rounded to `decimals`
  - a text (a profile name: long press or double click on a profile, or after storing a new one):
    `validate` gives the reason a text can't be used, then ok is disabled and the reason shown
  - a search (autoeq): every change goes to `oninput`, Enter to `onsubmit`; no ok. Leaving the
    field doesn't close it (tapping a result in the list takes the focus), only cancel or Escape.
    With `onfile` and a mouse (`pointer: fine`, a pc, not the touch screen): a `browse` button
    for a file, and a file dropped on the bar.
  Escape, cancel or leaving the field (except a search) cancels.
-->
<script lang="ts" module>
  export type NumberEntry = {
    kind?: 'number';
    label: string;
    unit: string;
    value: number;
    min: number;
    max: number;
    decimals: number;
    apply: (value: number) => void;
  };

  export type TextEntry = {
    kind: 'text';
    label: string;
    value: string;
    maxLength: number;
    /** '' when the text can be used, else the reason */
    validate: (value: string) => string;
    apply: (value: string) => void;
  };

  export type SearchEntry = {
    kind: 'search';
    label: string;
    value: string;
    /** shown below the label, e.g. the shortest search */
    note: string;
    oninput: (value: string) => void;
    onsubmit: (value: string) => void;
    /** a file chosen with browse or dropped on the bar; `fileNote` below the note (mouse only) */
    onfile?: (file: File) => void;
    fileNote?: string;
  };

  export type ValueEntry = NumberEntry | TextEntry | SearchEntry;
</script>

<script lang="ts">
  let { entry, onclose }: { entry: ValueEntry; onclose: () => void } = $props();

  // number or text input, both bound
  let input = $state<HTMLInputElement>();
  let invalid = $state(false);
  let text = $state('');

  // svelte-ignore state_referenced_locally
  if (entry.kind === 'text' || entry.kind === 'search') text = entry.value;

  const number = $derived(entry.kind === 'text' || entry.kind === 'search' ? null : entry);
  const factor = $derived(Math.pow(10, number?.decimals ?? 0));
  const show = (v: number) => (Math.round(v * factor) / factor).toFixed(number?.decimals ?? 0);

  const hint = $derived(entry.kind === 'text' ? entry.validate(text) : '');

  $effect(() => {
    input?.focus();
    input?.select();
  });

  function apply() {
    if (entry.kind === 'search') {
      entry.onsubmit(text);
      return;
    }
    if (entry.kind === 'text') {
      if (hint) return;
      entry.apply(text.trim());
      onclose();
      return;
    }
    if (!input) return;
    // a comma is accepted as decimal separator
    const value = Number(String(input.value).trim().replace(',', '.'));
    if (input.value.trim() === '' || !Number.isFinite(value)) {
      invalid = true;
      input.focus();
      return;
    }
    const clamped = Math.min(Math.max(value, entry.min), entry.max);
    entry.apply(Math.round(clamped * factor) / factor);
    onclose();
  }

  function onkeydown(e: KeyboardEvent) {
    if (e.key === 'Enter') {
      e.preventDefault();
      apply();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onclose();
    } else {
      invalid = false;
    }
  }

  // the buttons don't take the focus, else leaving the field would cancel first
  const keepFocus = (e: Event) => e.preventDefault();

  // search with onfile: browse (a hidden file input) and dropping a file on the bar
  let fileInput = $state<HTMLInputElement>();
  const onfile = $derived(entry.kind === 'search' ? entry.onfile : undefined);

  function chosen() {
    const file = fileInput?.files?.[0];
    // the same file can be chosen again
    if (fileInput) fileInput.value = '';
    if (file) onfile?.(file);
  }

  function dragover(e: DragEvent) {
    if (!onfile) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
  }

  function drop(e: DragEvent) {
    if (!onfile) return;
    e.preventDefault();
    const file = e.dataTransfer?.files[0];
    if (file) onfile(file);
  }
</script>

<div class="EqValueEntry" role="dialog" tabindex="-1" aria-label="enter {entry.label}" ondragover={dragover} ondrop={drop}>
  <div class="EqValueEntry-title">
    {entry.label}
    {#if entry.kind === 'text'}
      <span class="EqValueEntry-range">1 – {entry.maxLength} characters</span>
    {:else if entry.kind === 'search'}
      <span class="EqValueEntry-range">{entry.note}</span>
      {#if entry.onfile && entry.fileNote}
        <span class="EqValueEntry-range EqValueEntry-mouse">{entry.fileNote}</span>
      {/if}
    {:else}
      <span class="EqValueEntry-range">{show(entry.min)} – {show(entry.max)} {entry.unit}</span>
    {/if}
  </div>
  {#if entry.kind === 'search'}
    {@const search = entry}
    <input
      bind:this={input}
      bind:value={text}
      class="EqValueEntry-text"
      type="text"
      inputmode="search"
      enterkeyhint="search"
      autocomplete="off"
      spellcheck="false"
      aria-label={entry.label}
      oninput={() => search.oninput(text)}
      {onkeydown}
    />
  {:else if entry.kind === 'text'}
    <input
      bind:this={input}
      bind:value={text}
      class="EqValueEntry-text"
      class:invalid={hint !== ''}
      type="text"
      inputmode="text"
      autocomplete="off"
      spellcheck="false"
      aria-label={entry.label}
      {onkeydown}
      onblur={onclose}
    />
    <span class="EqValueEntry-hint">{hint}</span>
  {:else}
    <input
      bind:this={input}
      class:invalid
      type="number"
      inputmode="decimal"
      step="any"
      min={entry.min}
      max={entry.max}
      value={show(entry.value)}
      aria-label={entry.label}
      {onkeydown}
      onblur={onclose}
    />
    <span class="EqValueEntry-unit">{entry.unit}</span>
  {/if}
  {#if entry.kind !== 'search'}
    <div class="EqValueEntry-action" class:disabled={hint !== ''}>
      ok
      <button class="button-black" aria-label="apply" disabled={hint !== ''} onmousedown={keepFocus} onclick={apply}></button>
    </div>
  {/if}
  {#if onfile}
    <div class="EqValueEntry-action EqValueEntry-mouse">
      browse
      <button class="button-black" aria-label="choose a parametric eq file" onclick={() => fileInput?.click()}></button>
      <input bind:this={fileInput} type="file" accept=".txt,text/plain" hidden onchange={chosen} />
    </div>
  {/if}
  <div class="EqValueEntry-action">
    cancel
    <button class="button-black" aria-label="cancel" onmousedown={keepFocus} onclick={onclose}></button>
  </div>
</div>

<style>
  .EqValueEntry {
    display: flex;
    align-items: flex-end;
    gap: 16px;
    padding: 10px 18px 12px 18px;
    border-radius: 10px;
    background: #313f4a;
    border: 2px solid #bdc9d7;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.6);
    color: white;
    font-weight: bold;
    text-transform: uppercase;
    font-size: small;
  }

  .EqValueEntry-title {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 4px;
    font-size: 15px;
    padding-bottom: 6px;
  }

  .EqValueEntry-range {
    font-size: 11px;
    color: #9fb0bf;
    text-transform: none;
  }

  .EqValueEntry input {
    width: 160px;
    height: 40px;
    box-sizing: border-box;
    padding: 0 10px;
    border-radius: 6px;
    border: 2px solid #4f5a63;
    background: #0a0c0e;
    color: white;
    font: 600 24px 'Segoe UI', system-ui, sans-serif;
    text-align: right;
    outline: none;
  }

  /* a name: wider, left aligned */
  .EqValueEntry input.EqValueEntry-text {
    width: 360px;
    font-size: 20px;
    text-align: left;
  }

  .EqValueEntry input:focus {
    border-color: #e8e8e8;
  }

  .EqValueEntry input.invalid {
    border-color: #e5484d;
  }

  /* no spin buttons: the value is typed */
  .EqValueEntry input::-webkit-inner-spin-button,
  .EqValueEntry input::-webkit-outer-spin-button {
    -webkit-appearance: none;
    margin: 0;
  }

  .EqValueEntry-unit {
    padding-bottom: 10px;
    font-size: 14px;
  }

  /* the reason a name can't be used, room for the longest so the bar doesn't change size */
  .EqValueEntry-hint {
    min-width: 100px;
    padding-bottom: 12px;
    font-size: 12px;
    color: #ff9a8f;
    text-align: left;
  }

  .EqValueEntry-action {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
  }

  .EqValueEntry-action.disabled {
    opacity: 0.4;
  }

  /* browse and its note only with a mouse as the main pointer (a pc), not on the touch screen */
  .EqValueEntry-mouse {
    display: none !important;
  }

  @media (pointer: fine) {
    .EqValueEntry-mouse {
      display: flex !important;
    }
  }

  .EqValueEntry-action button:disabled {
    cursor: default;
  }
</style>
