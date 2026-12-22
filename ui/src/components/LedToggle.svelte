<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  let {
    title,
    value = false,
    dimmed = false,
    style,
  }: { title: string | number; value?: boolean; dimmed?: boolean; style?: string } = $props();
</script>

<div class="LedToggle" {style}>
  <div class="LedToggle-title">{title}</div>
  <div class={value ? 'LedToggle-led-on' : 'LedToggle-led-off'} class:LedToggle-dimmed={value && dimmed}></div>
</div>

<style>
  .LedToggle {
    margin: 0 auto;
    padding-right: 4px;
    text-align: center;
  }

  .LedToggle-led-on,
  .LedToggle-led-off {
    width: 16px;
    height: 16px;
    background-size: 60%;
    background-repeat: no-repeat;
    background-position: center;
  }

  .LedToggle-led-on {
    background-image: url('/images/ledred_s.png');
  }

  .LedToggle-led-off {
    background-image: url('/images/ledredoff_s.png');
  }

  /* lit but dimmed, e.g. the selected preset is changed (dirty) */
  .LedToggle-dimmed {
    filter: brightness(0.65);
  }
</style>
