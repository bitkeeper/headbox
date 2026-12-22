// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Knob skin of the eq editor: dark round knob with a white pointer and the value in the middle.
 * Same 207 x 207 viewBox and knob center (103.5) as skinS10, so KnobDb's overlay (0 dB tick)
 * and the value ring (KnobRing) fit around it. The ring is not part of the skin: it shows the
 * value, the skin only rotates the #knob element.
 */
import type { KnobSkin } from './types';

const skinEq: KnobSkin = {
  knobX: 70,
  knobY: 70,
  svg: `<svg xmlns="http://www.w3.org/2000/svg" width="207px" height="207px" viewBox="0 0 207 207" version="1.1">
    <defs>
        <radialGradient id="eq-knob-face" cx="50%" cy="30%" r="72%">
            <stop stop-color="#4a4a4a" offset="0%"/>
            <stop stop-color="#141414" offset="100%"/>
        </radialGradient>
    </defs>
    <circle cx="103.5" cy="106.5" r="71" fill="#000000" fill-opacity="0.55"/>
    <!-- knob radius 70: KnobDb's 0 dB tick (radius 74..84) fits between the knob and the ring -->
    <g id="knob" transform="translate(33.5, 33.5)">
        <circle cx="70" cy="70" r="70" fill="url(#eq-knob-face)" stroke="#000000" stroke-width="1"/>
        <circle cx="70" cy="70" r="68.5" fill="none" stroke="#ffffff" stroke-opacity="0.12" stroke-width="1.5"/>
        <rect x="67" y="7" width="6" height="19" rx="3" fill="#ffffff"/>
    </g>
    <!-- KnobDb puts its label at x=100, the translate centers it on the knob -->
    <g id="label" transform="translate(3.5, 0)">
        <g id="labeltext">
            <text font-family="Segoe UI, system-ui, sans-serif" font-size="34" font-weight="600" fill="#ffffff">
                <tspan x="100" y="115">0.0</tspan>
            </text>
        </g>
    </g>
</svg>`,
};

export default skinEq;
