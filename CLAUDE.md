# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Headbox is a headphone DSP on CamillaDSP. The repository holds two parts that only talk through
socket.io (`/ws/socket.io`, port 9090), each with its own CLAUDE.md:

- `backend/`: Python backend (package `backend/headbox/`, venv `backend/.venv`). It owns all
  state, drives CamillaDSP and serves the UI build. See `backend/CLAUDE.md`.
- `ui/`: touch UI (Svelte 5 + TypeScript + Vite). See `ui/CLAUDE.md`.

Keep that boundary: the UI never imports from `backend/`, and the backend only reads the build
output in `ui/dist`.

`system/` holds the system parts that run as root, apart from the backend: the USB gadget script
and its systemd units, the source units and the polkit rule (`docs/USB_OTG_PLAN.md`), and
`headbox-keep-playback.py`, which the package's `postinst` runs to keep the output device of
`headbox.yml` on an upgrade (`docs/DEBIAN_PACKAGE_PLAN.md`, 10; tested in
`backend/tests/test_keep_playback.py`).

Shared at the root: `config/` (CamillaDSP config, `rooms.yml`, `crossfeed.yml`, `sources.yml`) and `data/`
(runtime `state.yml`, not committed), both read and written only by the backend. `docs/` has the
plans (BRIR, PEQ, VU meter, monorepo).

## Running both

```sh
cd backend && python headbox/main.py   # backend on :9090
cd ui && npm run dev                   # UI dev server on :5173, proxies /ws to :9090
cd ui && npm run build                 # -> ui/dist, served by the backend on :9090
```

## Changes across both parts

Every state key is a socket.io event with the same name in both directions. A new control needs:

- a field with its default in `HeadboxState` (`ui/src/lib/backend/state.svelte.ts`)
- a field in `HeadBoxPreset` or `HeadBoxConfig` (`backend/headbox/configuration.py`) and a
  `@socketio_event` method with the same name in `backend/headbox/eventhandlers.py`

Change both parts in the same commit.

## Live hardware

The backend drives real audio hardware (CamillaDSP at 192.168.178.33, set in `backend/.env`). Don't start it against the
device or send audio-affecting events without the user's go-ahead. Details per part are in
`backend/CLAUDE.md` and `ui/CLAUDE.md`.
