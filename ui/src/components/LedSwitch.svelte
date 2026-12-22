<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import LedToggle from './LedToggle.svelte';

  let {
    title = 'on',
    active = false,
    dimmed = false,
    buttonCls = 'button-grey',
    onclick,
  }: {
    title?: string | number;
    active?: boolean;
    /** dim the led while active */
    dimmed?: boolean;
    buttonCls?: string;
    onclick?: () => void;
  } = $props();
</script>

<div class="LedSwitch-enable-box">
  <LedToggle {title} value={active} {dimmed} />
  <button class={buttonCls} {onclick} aria-label={String(title)}></button>
</div>

<style>
  .LedSwitch-enable-box {
    display: flex;
    flex-direction: row;
    padding-left: 0px;
    padding-right: 20px;
  }
</style>
