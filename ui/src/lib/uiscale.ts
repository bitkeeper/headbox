// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Scales the ui (designed for the 1920 x 550 kiosk display) to fit the browser window, between
 * MIN_SCALE and MAX_SCALE. Below MIN_SCALE the window scrolls. The factor goes to the css variable
 * --ui-scale, which `.App` uses as its `zoom` (app.css).
 * Phones and tablets get the whole page scaled by the viewport meta tag (width=1920) in index.html:
 * there the window is 1920 css px wide, so the factor here stays (about) 1.
 */
export const UI_WIDTH = 1920;
export const UI_HEIGHT = 550;
export const MIN_SCALE = 0.6;
export const MAX_SCALE = 1.0;

/** fit factor for a window size, rounded down so the ui never overflows the window by rounding */
export function fitScale(width: number, height: number): number {
  const fit = Math.min(width / UI_WIDTH, height / UI_HEIGHT);
  const scale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, fit));
  return Math.floor(scale * 1000) / 1000;
}

function apply() {
  document.documentElement.style.setProperty('--ui-scale', String(fitScale(window.innerWidth, window.innerHeight)));
}

/** set the factor now and on every window resize */
export function initUiScale() {
  apply();
  window.addEventListener('resize', apply);
}

/**
 * zoom factor of an element: screen px (getBoundingClientRect, pointer events) per css px of its
 * layout (offsetHeight, sizes in its own styles). 1 when the element has no height.
 */
export function elementZoom(el: HTMLElement): number {
  const h = el.offsetHeight;
  return h ? el.getBoundingClientRect().height / h : 1;
}
