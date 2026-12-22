// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/// <reference types="svelte" />
/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** socket.io backend url; empty = same origin (served by headbox or via dev proxy) */
  readonly VITE_BACKEND_URL?: string;
  /** CamillaDSP websocket url override; empty = use the backend event cdsp_location */
  readonly VITE_CDSP_URL?: string;
  /** extra delay of the level meters in ms (may be negative), e.g. for a DAC with known latency */
  readonly VITE_CDSP_LEVEL_OFFSET_MS?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
