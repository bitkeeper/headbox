// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Detects clipping from CamillaDSP's clipped-sample counter (GetClippedSamples).
 *
 * The counter counts all channels since CamillaDSP started and is never reset by the ui
 * (read-only). The first value after a (re)connect only sets the baseline. A lower value
 * means CamillaDSP restarted, and becomes the new baseline. See docs/VU_METER_PLAN.md §3.2.
 */
export class ClipCounter {
  #last: number | null = null;

  /** returns true when samples clipped since the previous update */
  update(count: number): boolean {
    const last = this.#last;
    this.#last = count;
    return last !== null && count > last;
  }

  /** forget the baseline, e.g. after a reconnect */
  reset() {
    this.#last = null;
  }
}
