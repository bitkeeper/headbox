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
