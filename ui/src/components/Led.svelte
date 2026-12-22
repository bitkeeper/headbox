<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import type { Snippet } from 'svelte';

  let {
    title,
    value = false,
    ledRight = false,
    warning = false,
    style,
    after,
  }: {
    title: string | number;
    value?: boolean;
    /** show the led right of the title */
    ledRight?: boolean;
    /** orange instead of red when on: selected, but not usable (a room whose files are missing) */
    warning?: boolean;
    style?: string;
    /** shown after the title, in the same row (an icon) */
    after?: Snippet;
  } = $props();
</script>

<div class="Led" class:Led-right={ledRight} {style}>
  <div class={value ? (warning ? 'Led-led-on Led-led-warning' : 'Led-led-on') : 'Led-led-off'}></div>
  <div class="Led-title">{title}</div>
  {@render after?.()}
</div>

<style>
  .Led {
    margin: 0 auto;
    display: flex;
    align-items: center;
    padding-top: 5px;
    padding-bottom: 10px;
  }

  .Led-led-on,
  .Led-led-off {
    flex-shrink: 0;
    padding-right: 5px;
    width: 12px;
    height: 12px;
    background-size: 60%;
    background-repeat: no-repeat;
    background-position: left center;
  }

  /* mirrored: title first, the led right of it with the same spacing */
  .Led-right {
    flex-direction: row-reverse;
  }

  .Led-right .Led-led-on,
  .Led-right .Led-led-off {
    padding-right: 0;
    padding-left: 5px;
    background-position: right center;
  }

  .Led-led-on {
    background-image: url('/images/ledred_s.png');
  }

  .Led-led-off {
    background-image: url('/images/ledredoff_s.png');
  }

  .Led-led-on.Led-led-warning {
    background-image: url('/images/ledorange_s.png');
  }
</style>
