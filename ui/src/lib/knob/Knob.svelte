<!--
SPDX-FileCopyrightText: 2018 Hugo Zapata
SPDX-FileCopyrightText: 2010-2021 Mike Bostock
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only AND MIT AND ISC

A port of react-rotary-knob 3.0.3 (https://github.com/hugozap/react-rotary-knob, MIT) with the
input handling of d3-drag 3.0.0 (https://github.com/d3/d3-drag, ISC). The changes and additions
are headbox's own (GPL-3.0-only).
-->

<script lang="ts" module>
  let instanceCount = 0;

  /** make the ids in <defs> unique per knob instance (like the svg injector used by react-rotary-knob) */
  function uniquifyIds(svg: SVGSVGElement) {
    const suffix = `-k${++instanceCount}`;
    const all = [...svg.querySelectorAll('*')];
    for (const def of svg.querySelectorAll('defs [id]')) {
      const id = def.id,
        newId = id + suffix;
      def.id = newId;
      for (const el of all) {
        for (const attr of [...el.attributes]) {
          if (attr.value === `#${id}` || attr.value.includes(`url(#${id})`)) {
            el.setAttributeNS(
              attr.namespaceURI,
              attr.name,
              attr.value === `#${id}` ? `#${newId}` : attr.value.split(`url(#${id})`).join(`url(#${newId})`),
            );
          }
        }
      }
    }
  }

  /** render the element as child of <body> (drag helper overlay) */
  function portal(node: HTMLElement) {
    document.body.appendChild(node);
    return { destroy: () => node.remove() };
  }
</script>

<!--
  Generic rotary knob, a port of react-rotary-knob 3.0.3 with the same interaction:
  - relative dragging: the knob turns by the change of the pointer angle around the center,
    starting from the angle of the value at drag start
  - precise mode: the angle is only tracked once the pointer is `unlockDistance` px away from
    the center; a helper overlay shows the drag distance, unlock circle and value direction
  - controlled: the knob always shows `value`; `onchange` reports the requested value
  - after a drag a hidden range input gets focus, so the arrow keys change the value by `step`
  - optional `onedit` (enter the value exactly): long press on touch, double click with the mouse.
    With it a touch only starts turning once the finger moved `holdSlop` px, so holding still
    never changes the value; after `holdMs` the knob lights up and releasing calls `onedit`.
    Without `onedit` the knob behaves as before.
-->
<script lang="ts">
  import type { KnobSkin } from './types';
  import { getAngleForPoint, knobScale, valueToAngle, angleToValue } from './knobMath';

  let {
    value,
    min = 0,
    max = 100,
    clampMin = 0,
    clampMax = 360,
    rotateDegrees = 0,
    skin,
    label,
    labelSelector = '#labeltext text tspan',
    labelAttrs = {},
    preciseMode = true,
    unlockDistance = 100,
    step = 1,
    style = '',
    onchange,
    onstart,
    onend,
    onedit,
    holdMs = 500,
    holdSlop = 8,
  }: {
    value: number;
    min?: number;
    max?: number;
    clampMin?: number;
    clampMax?: number;
    rotateDegrees?: number;
    skin: KnobSkin;
    /** text for the skin's label element(s) */
    label?: (value: number) => string;
    labelSelector?: string;
    labelAttrs?: Record<string, string>;
    preciseMode?: boolean;
    unlockDistance?: number;
    step?: number;
    style?: string;
    onchange?: (value: number) => void;
    onstart?: () => void;
    onend?: () => void;
    /** enter the value exactly: long press (touch) or double click (mouse) */
    onedit?: () => void;
    /** long press time */
    holdMs?: number;
    /** finger movement (px) that makes a touch a drag instead of a long press */
    holdSlop?: number;
  } = $props();

  /** lit while a long press is recognized, until the finger is released */
  let held = $state(false);

  let container: HTMLDivElement;
  let input: HTMLInputElement;

  type SkinParts = { svg: SVGSVGElement; knob: Element | null; knobTransform: string; labels: Element[] };
  let parts = $state.raw<SkinParts | null>(null);

  const scale = $derived(knobScale(min, max, clampMin, clampMax));
  const angle = $derived(valueToAngle(scale, rotateDegrees, value));

  $effect(() => {
    // the skin svg is rendered with {@html}; pick up its elements once it is in the DOM
    skin.svg;
    const svg = container.querySelector('svg')!;
    svg.style.width = '100%';
    svg.style.height = '100%';
    uniquifyIds(svg);
    const knob = svg.querySelector('#knob');
    parts = {
      svg,
      knob,
      knobTransform: knob?.getAttribute('transform') ?? '',
      labels: [...svg.querySelectorAll(labelSelector)],
    };
  });

  $effect(() => {
    if (!parts) return;
    parts.knob?.setAttribute('transform', `${parts.knobTransform} rotate(${angle}, ${skin.knobX}, ${skin.knobY})`);
    const text = label?.(value);
    for (const el of parts.labels) {
      for (const [name, attrValue] of Object.entries(labelAttrs)) el.setAttribute(name, attrValue);
      if (text !== undefined) el.textContent = text;
    }
  });

  // ---- dragging ----
  // Same input handling as d3-drag 3.0.0 (used by react-rotary-knob): mouse and touch events,
  // not pointer events, so the coordinates (whole pixels for the mouse) and the touch slop
  // behaviour are identical.

  type Point = { x: number; y: number };
  type Gesture = { drag(p: Point): void; end(): void };

  let dragging = $state(false);
  let dragDistance = $state(0);
  let valueAngle = $state(0);
  let helperCenter = $state({ x: 0, y: 0 });

  // Rotation center = center of the container box including its padding, taken at mount, as
  // react-rotary-knob does. (With padding-top this is not the visual center of the knob.)
  let cx = 0,
    cy = 0;

  /** position relative to the top left of the container (d3 pointer) */
  function point(src: { clientX: number; clientY: number }): Point {
    const rect = container.getBoundingClientRect();
    return { x: src.clientX - rect.left - container.clientLeft, y: src.clientY - rect.top - container.clientTop };
  }

  /** react-rotary-knob started(): one drag gesture starting at `start` */
  function started(start: Point): Gesture {
    // measured again for every drag: the ui scale (zoom) can change after mount
    const rect = container.getBoundingClientRect();
    cx = rect.width / 2;
    cy = rect.height / 2;
    const initialAngle = valueToAngle(scale, rotateDegrees, value);
    if (parts) {
      // the helper overlay is centered on the knob svg
      const box = parts.svg.getBoundingClientRect();
      helperCenter = { x: box.left + box.width / 2, y: box.top + box.width / 2 };
    }
    onstart?.();
    let startAngle = getAngleForPoint(start.x - cx, start.y - cy);
    // in precise mode the angle is not monitored until distance >= unlockDistance
    let monitoring = false;
    dragging = true;
    dragDistance = 0;

    return {
      drag(p: Point) {
        const currentPos = { x: p.x - cx, y: p.y - cy };
        const distanceFromCenter = Math.sqrt(Math.pow(currentPos.x, 2) + Math.pow(currentPos.y, 2));

        if (preciseMode) {
          if (!monitoring && distanceFromCenter >= unlockDistance) {
            // start monitoring from here
            startAngle = getAngleForPoint(currentPos.x, currentPos.y);
            monitoring = true;
          }
        } else {
          monitoring = true;
        }

        const currentAngle = getAngleForPoint(currentPos.x, currentPos.y);
        let finalAngle = initialAngle + (currentAngle - startAngle);
        if (finalAngle < 0) {
          finalAngle += 360;
        } else if (finalAngle > 360) {
          finalAngle -= 360;
        }
        if (monitoring) {
          onchange?.(angleToValue(scale, rotateDegrees, finalAngle));
        }
        dragDistance = distanceFromCenter;
        valueAngle = monitoring ? finalAngle : initialAngle;
      },
      end() {
        dragging = false;
        onend?.();
        // focus the hidden input so the knob can be moved with the arrow keys
        input.focus();
      },
    };
  }

  $effect(() => {
    const el = container;
    const view = window;
    const rect = el.getBoundingClientRect();
    cx = rect.width / 2;
    cy = rect.height / 2;

    const gestures = new Map<number | 'mouse', Gesture>();
    const nonpassivecapture = { capture: true, passive: false };
    let touchending: ReturnType<typeof setTimeout> | null = null;
    let mousedownx = 0,
      mousedowny = 0,
      mousemoving = false;

    const noevent = (e: Event) => {
      e.preventDefault();
      e.stopImmediatePropagation();
    };

    function mousedowned(e: MouseEvent) {
      // d3 default filter: ignore right click and ctrl click
      if (touchending || e.ctrlKey || e.button) return;
      gestures.set('mouse', started(point(e)));
      view.addEventListener('mousemove', mousemoved, nonpassivecapture);
      view.addEventListener('mouseup', mouseupped, nonpassivecapture);
      // no native drag or text selection while dragging
      view.addEventListener('dragstart', noevent, nonpassivecapture);
      view.addEventListener('selectstart', noevent, nonpassivecapture);
      e.stopImmediatePropagation();
      mousemoving = false;
      mousedownx = e.clientX;
      mousedowny = e.clientY;
    }

    function mousemoved(e: MouseEvent) {
      noevent(e);
      if (!mousemoving) {
        const dx = e.clientX - mousedownx,
          dy = e.clientY - mousedowny;
        mousemoving = dx * dx + dy * dy > 0;
      }
      gestures.get('mouse')?.drag(point(e));
    }

    function mouseupped(e: MouseEvent) {
      view.removeEventListener('mousemove', mousemoved, nonpassivecapture);
      view.removeEventListener('mouseup', mouseupped, nonpassivecapture);
      view.removeEventListener('dragstart', noevent, nonpassivecapture);
      view.removeEventListener('selectstart', noevent, nonpassivecapture);
      if (mousemoving) {
        // suppress the click that follows a drag
        view.addEventListener('click', noevent, nonpassivecapture);
        setTimeout(() => view.removeEventListener('click', noevent, nonpassivecapture), 0);
      }
      noevent(e);
      const gesture = gestures.get('mouse');
      gestures.delete('mouse');
      gesture?.end();
    }

    // with onedit: touches that are not yet a drag or a long press
    type Pending = { start: Point; clientX: number; clientY: number; long: boolean; timer: ReturnType<typeof setTimeout> };
    const pending = new Map<number, Pending>();

    function touchstarted(e: TouchEvent) {
      if (e.ctrlKey) return;
      for (const touch of e.changedTouches) {
        e.stopImmediatePropagation();
        if (onedit) {
          // wait: a drag once the finger moves, a long press when it holds still
          const p: Pending = {
            start: point(touch),
            clientX: touch.clientX,
            clientY: touch.clientY,
            long: false,
            timer: setTimeout(() => {
              p.long = true;
              held = true;
            }, holdMs),
          };
          pending.set(touch.identifier, p);
        } else {
          gestures.set(touch.identifier, started(point(touch)));
        }
      }
    }

    function touchmoved(e: TouchEvent) {
      for (const touch of e.changedTouches) {
        const p = pending.get(touch.identifier);
        if (p) {
          noevent(e);
          const dx = touch.clientX - p.clientX,
            dy = touch.clientY - p.clientY;
          // after a long press the finger may move, it stays a long press until released
          if (!p.long && dx * dx + dy * dy > holdSlop * holdSlop) {
            clearTimeout(p.timer);
            pending.delete(touch.identifier);
            // a drag from where the finger went down
            const gesture = started(p.start);
            gestures.set(touch.identifier, gesture);
            gesture.drag(point(touch));
          }
          continue;
        }
        const gesture = gestures.get(touch.identifier);
        if (gesture) {
          noevent(e);
          gesture.drag(point(touch));
        }
      }
    }

    function touchended(e: TouchEvent) {
      // ghost mouse events after a touch are ignored for 500ms
      if (touchending) clearTimeout(touchending);
      touchending = setTimeout(() => (touchending = null), 500);
      for (const touch of e.changedTouches) {
        const p = pending.get(touch.identifier);
        if (p) {
          // a tap or a long press, the value didn't change
          e.stopImmediatePropagation();
          clearTimeout(p.timer);
          pending.delete(touch.identifier);
          if (p.long) {
            held = false;
            if (e.type === 'touchend') {
              // no emulated mouse events and click: they would take the focus from the input field
              e.preventDefault();
              onedit?.();
            }
          }
          continue;
        }
        const gesture = gestures.get(touch.identifier);
        if (gesture) {
          e.stopImmediatePropagation();
          gestures.delete(touch.identifier);
          gesture.end();
        }
      }
    }

    function dblclicked(e: MouseEvent) {
      if (!onedit || touchending) return;
      noevent(e);
      onedit();
    }

    function contextmenued(e: Event) {
      // the browser's long press reaction (menu, text selection) would interfere with the long press
      if (onedit) e.preventDefault();
    }

    el.addEventListener('mousedown', mousedowned);
    el.addEventListener('dblclick', dblclicked);
    el.addEventListener('contextmenu', contextmenued);
    const touchable = navigator.maxTouchPoints || 'ontouchstart' in el;
    if (touchable) {
      el.addEventListener('touchstart', touchstarted);
      el.addEventListener('touchmove', touchmoved, { passive: false });
      el.addEventListener('touchend', touchended);
      el.addEventListener('touchcancel', touchended);
      el.style.touchAction = 'none';
      el.style.setProperty('-webkit-tap-highlight-color', 'rgba(0,0,0,0)');
    }

    return () => {
      el.removeEventListener('mousedown', mousedowned);
      el.removeEventListener('dblclick', dblclicked);
      el.removeEventListener('contextmenu', contextmenued);
      for (const p of pending.values()) clearTimeout(p.timer);
      pending.clear();
      held = false;
      el.removeEventListener('touchstart', touchstarted);
      el.removeEventListener('touchmove', touchmoved);
      el.removeEventListener('touchend', touchended);
      el.removeEventListener('touchcancel', touchended);
      view.removeEventListener('mousemove', mousemoved, nonpassivecapture);
      view.removeEventListener('mouseup', mouseupped, nonpassivecapture);
      view.removeEventListener('dragstart', noevent, nonpassivecapture);
      view.removeEventListener('selectstart', noevent, nonpassivecapture);
      if (touchending) clearTimeout(touchending);
    };
  });

  function oninput(e: Event & { currentTarget: HTMLInputElement }) {
    onchange?.(Number(e.currentTarget.value));
    // controlled input: show `value` until the new value comes back
    e.currentTarget.value = String(value);
  }

  // helper overlay
  const unlocked = $derived(unlockDistance <= dragDistance);
  const markColor = $derived(unlocked ? 'green' : 'grey');
  const fillColor = $derived(unlocked ? '#88E22D' : '#D8D8D8');
  const markerRad = $derived(((valueAngle - 90) * Math.PI) / 180);
</script>

<div
  bind:this={container}
  class="knob"
  class:dragging
  class:held
  style="width: 50px; height: 50px; overflow: hidden; position: relative; {style}"
><input
    bind:this={input}
    type="range"
    {min}
    {max}
    {step}
    {value}
    {oninput}
    style="width: 50%; position: absolute; top: 0; left: -100%"
  />{@html skin.svg}</div>

{#if dragging && preciseMode}
  <div use:portal class="knob-helpers">
    <svg style="position: absolute; top: 0; left: 0" width="100%" height="100%">
      <defs>
        <marker id="Triangle" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 0 0 L 10 5 L 0 10 z" />
        </marker>
      </defs>
      <!-- current drag distance -->
      <circle stroke={markColor} fill={fillColor} fill-opacity="0.02" r={dragDistance} cx={helperCenter.x} cy={helperCenter.y} />
      <!-- minimum drag distance -->
      {#if unlockDistance >= dragDistance}
        <circle
          stroke={markColor}
          fill={fillColor}
          fill-opacity="0"
          r={unlockDistance}
          cx={helperCenter.x}
          cy={helperCenter.y}
          stroke-dasharray="5, 5"
        />
      {/if}
      <!-- value direction -->
      <line
        x1={helperCenter.x}
        y1={helperCenter.y}
        x2={helperCenter.x + dragDistance * Math.cos(markerRad)}
        y2={helperCenter.y + dragDistance * Math.sin(markerRad)}
        stroke="black"
        stroke-width="2"
        marker-end="url(#Triangle)"
      />
    </svg>
  </div>
{/if}

<style>
  /* long press recognized: release to enter the value */
  .knob.held {
    filter: brightness(1.45) drop-shadow(0 0 6px rgba(255, 255, 255, 0.6));
  }

  .knob-helpers {
    width: 100%;
    height: 100vh;
    top: 0;
    left: 0;
    z-index: 2147483647;
    margin: 0;
    padding: 0;
    box-sizing: border-box;
    position: fixed;
    pointer-events: none;
  }
</style>
