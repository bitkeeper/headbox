<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import type { Snippet } from 'svelte';

  let {
    title,
    style,
    tooltip,
    direction = 'column',
    bottom,
    children,
  }: {
    title: string;
    style?: string;
    tooltip?: string;
    direction?: 'column' | 'row';
    /** the bottom button(s) of the view, at the same distance from the bottom of the box in all
        views (the bottom of the button 26 px above the bottom of the box), whatever is above */
    bottom?: Snippet;
    children: Snippet;
  } = $props();
</script>

<!-- plain divs, not fieldset / legend: a fieldset puts an anonymous box around its content, so
     sizes and positions inside it don't follow the box (e.g. a half height box) -->
<div class="Box" {style}>
  <div class="Box-legend">
    <div data-tip={tooltip} class="horizontally-spaced-content" style="align-items: center">
      {title}
    </div>
  </div>
  <div class="Box-items" style:flex-direction={direction}>
    {@render children()}
  </div>
  {#if bottom}
    <div class="Box-bottom">{@render bottom()}</div>
  {/if}
</div>

<style>
  .Box {
    padding: 0px 4px 0px 0px;
    margin: 10px 10px 10px 10px;
    border-radius: 10px;
    border: 0px;
    width: 200px;
    height: 510px;
    background-color: #313f4a;
    position: relative;
    /* like a fieldset: not narrower than its content */
    min-width: min-content;
  }

  /* at the same distance from the bottom of the box in all views */
  .Box-bottom {
    position: absolute;
    left: 0;
    /* the padding of the box at the right, so it is centered like the content */
    right: 4px;
    bottom: 26px;
    display: flex;
    flex-direction: column;
    align-items: center;
    color: white;
    text-transform: uppercase;
    font-size: small;
    font-weight: bold;
  }

  .Box-legend {
    border-radius: 10px 10px 0px 0px;
    background-color: #bdc9d7;
    /* the default padding of a legend; like a legend over the padding of the box at the right */
    padding: 0 2px;
    margin-right: -4px;
    font-weight: bold;
    color: #313f4a;
    text-transform: uppercase;
  }

  .Box-items {
    width: 100%;
    height: 100%;
    color: white;
    text-transform: uppercase;
    font-size: small;
    font-weight: bold;

    display: flex;
    flex-direction: column;
    align-items: center;
    position: relative;
  }
</style>
