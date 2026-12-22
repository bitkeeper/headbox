<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import type { Snippet } from 'svelte';

  let { style, children }: { style?: string; children: Snippet } = $props();
</script>

<div class="Container" {style}>
  {@render children()}
</div>

<style>
  .Container {
    display: flex;
    flex-direction: row;
    padding: 40px 40px 40px 40px;
  }
</style>
