<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  /**
   * Tri-state variant of Led: gray (offline), orange (inactive), green (active).
   * Reuses the red led images, recolored with css filters.
   */
  type LedStatusValue = 'offline' | 'inactive' | 'active';

  let { title, status, style }: { title: string; status: LedStatusValue; style?: string } = $props();
</script>

<div class="LedStatus" {style}>
  <div
    class="LedStatus-led"
    class:LedStatus-offline={status === 'offline'}
    class:LedStatus-inactive={status === 'inactive'}
    class:LedStatus-active={status === 'active'}
  ></div>
  <div class="LedStatus-title">{title}</div>
</div>

<style>
  .LedStatus {
    margin: 0 auto;
    display: flex;
    align-items: center;
    padding-top: 5px;
    padding-bottom: 10px;
  }

  .LedStatus-led {
    flex-shrink: 0;
    padding-right: 5px;
    width: 12px;
    height: 12px;
    background-size: 60%;
    background-repeat: no-repeat;
    background-position: left center;
  }

  .LedStatus-offline {
    background-image: url('/images/ledred_s.png');
    filter: grayscale(1) brightness(0.9);
  }

  .LedStatus-inactive {
    background-image: url('/images/ledred_s.png');
    filter: hue-rotate(35deg) saturate(1.5);
  }

  .LedStatus-active {
    background-image: url('/images/ledred_s.png');
    filter: hue-rotate(115deg) saturate(1.5);
  }
</style>
