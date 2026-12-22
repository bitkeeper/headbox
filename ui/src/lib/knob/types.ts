// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/** A knob skin: svg code plus the rotation center (knobX, knobY) of the #knob element */
export type KnobSkin = {
  svg: string;
  knobX: number;
  knobY: number;
};
