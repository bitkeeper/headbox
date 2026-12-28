# HeadboxUI: level meters (VU bars and needle meters), design and plan

Status: **implemented** (2026-10-05; the redraw limit, step 17, 2026-12-28), except steps 9 and 10
and the open points in §7.2.
Scope: `C:\data\work\headboxui` (Svelte 5 + TypeScript). The headbox backend (`C:\data\work\headbox`)
only got the read-only events `cdsp_location` (§4.9) and `meter_fps` (§4.11).

---

## 1. Goal

Show the left and right levels of CamillaDSP in the headbox UI, with a peak indicator.

- Two meter styles, selected in `App.svelte`: **VU bars** (`VuBar.svelte`) or **needle meters**
  (`VuNeedle.svelte`). Both have the same calibration (§4.2).
- **IN** (capture, before processing) or **OUT** (playback, after processing), selected with a
  black button in the view.
- The meters stay **in sync with what is heard**: the store delays the levels by CamillaDSP's
  playback buffer (§4.8).
- `Levels.svelte` is its own view in `src/views/` and sits in the row of sections.
- The UI gets the level data **directly from CamillaDSP over its websocket**, not through the
  headbox backend.
- All CamillaDSP models, stores and communication live in **`src/lib/camilladsp/`**.

## 2. Decision: direct connection from the browser to CamillaDSP

The alternative was a relay in the backend: the Python backend subscribes to CamillaDSP and
re-emits the levels over socket.io. Compared with that, the direct connection:

- leaves the backend unchanged. With the Python library, a level subscription takes over the
  websocket of its `CamillaClient`: `subscribe_events()` blocks in `recv()` while holding the
  client lock. A relay would therefore need a second client, a daemon thread, a stop flag and an
  `asyncio.run_coroutine_threadsafe` bridge. None of that is needed here.
- suits the browser WebSocket, which is event-driven, so a subscription never blocks anything.
- starts and stops on its own: the socket opens with the page and closes when the page unloads.
  CamillaDSP keeps a separate subscription for each client, so several screens work.
- has lower latency, with one hop fewer.

What it costs, and how this plan handles it:

| Cost / risk | Mitigation |
|---|---|
| The CamillaDSP wire protocol is re-implemented in TypeScript | Kept small (10 read-only commands, including the spectrum ones for later) and in one module (`protocol.ts`), with unit tests. The CamillaDSP version is logged on connect. |
| The CamillaDSP websocket has no authentication and must be reachable from the browser | Already the case: the backend connects to `192.168.178.33:1234` from another host. The UI client is **read-only by design**: `CdspCommand` only contains read commands. |
| The UI has two connections (backend and CamillaDSP), and each can be up or down on its own | The CamillaDSP connection has its own status and reconnect logic. The meters fall to the floor and are dimmed while it is disconnected. |
| An `https` page cannot open `ws://` | The UI is served over plain http. Noted as a constraint. |

**Rule:** the UI talks to CamillaDSP for monitoring only. Everything that changes audio (volume,
config, pipeline) keeps going through the headbox backend, which stays the single owner of state.

## 3. CamillaDSP websocket protocol (subset used)

Based on `camilladsp` 5.0.0 (`camillaws.py`, `levels.py`) in `backend/.venv`, and verified
against the CamillaDSP 5.0.0 that runs (§3.1–3.4).

Request (JSON text frame):

```json
{ "command": "<Name>", "value": <optional> }
```

Reply:

```json
{ "reply": "<Name>", "result": "Ok", "value": <payload> }
```

- When `result` is not `"Ok"`, it is an error name, for example `ProcessingStopped`,
  `ProcessingNotRunningError`, `InvalidRequestError` or `RateLimitExceededError`. An optional
  `message` field goes with it.
- An unknown command returns `{ "reply": "Invalid", "error": "..." }`.

Commands used:

| Command | Value | Reply value | Use |
|---|---|---|---|
| `GetVersion` | none | `"x.y.z"` | handshake and logging |
| `SubscribeVuLevels` | `{ "max_rate": 30, "attack": 10, "release": 10 }` (Hz, ms, ms; nearly raw, the meters apply their own ballistics) | none; followed by a stream of `VuLevelsEvent` | primary data source |
| `VuLevelsEvent` (event) | none | `{ playback_rms: number[], playback_peak: number[], capture_rms, capture_peak }`, in dB, 0 dB = full scale | level data, both sides |
| `StopSubscription` | none | none | sent before a planned close |
| `GetSignalLevelsSinceLast` | none | same keys as the VU event | **fallback** polling every 40 ms if `SubscribeVuLevels` is rejected (`Invalid`) |
| `GetClippedSamples` | none | integer | clip detection (store only, §3.2) |
| `GetBufferLevel` | none | integer, frames in the playback buffer | delay correction (§4.8) |
| `GetConfigJson` | none | the active config as a **JSON string** | samplerate and chunksize for the delay correction |

Silence is reported as about `-1000` dB, so it is clamped to the floor of the scale.

A connection that has subscribed is used for nothing else, because CamillaDSP rejects all other
commands on it (§3.2). All queries use a second socket.

### 3.1 Verified against the live system (2026-10-02)

The probe was a read-only Python script on `ws://192.168.178.33:1234`, run while music played.
The setup was then CamillaDSP **5.0.0**: capture `Stdin`, playback `Alsa`, samplerate 44100,
chunksize 4096, 2 channels. (The chunksize is 512 since 2026-10-05, see §3.4.)

Sample frames:

```text
>> {"command": "GetVersion"}
<< {"reply":"GetVersion","result":"Ok","value":"5.0.0"}
>> {"command": "GetState"}
<< {"reply":"GetState","result":"Ok","value":"Running"}
>> {"command": "GetChannelLabels"}
<< {"reply":"GetChannelLabels","result":"Ok","value":{"playback":null,"capture":null}}
>> {"command": "SubscribeVuLevels", "value": {"max_rate": 25, "attack": 10, "release": 300}}
<< {"reply":"SubscribeVuLevels","result":"Ok"}
<< {"reply":"VuLevelsEvent","result":"Ok","value":{"playback_rms":[-41.782547,-43.822617],"playback_peak":[-33.166927,-34.600975],"capture_rms":[-16.53926,-14.065467],"capture_peak":[-7.070101,-3.6243625]}}
<< {"reply":"VuLevelsEvent","result":"Ok","value":{"playback_rms":[-29.540548,-28.33557],"playback_peak":[-20.269653,-18.404684],"capture_rms":[-16.53926,-14.065467],"capture_peak":[-7.070101,-3.6243625]}}
>> {"command": "StopSubscription"}
<< {"reply":"StopSubscription","result":"Ok"}
>> {"command": "GetBogus"}
<< {"reply":"Invalid","error":"unknown variant `GetBogus`, expected one of `SetConfigFilePath`, ..."}
```

Findings and their consequences for the implementation:

| Finding | Consequence |
|---|---|
| The request/reply format matches §3. A subscription reply has **no `value`**. Events use `reply: "VuLevelsEvent"`. | `decode()` treats `value` as optional. |
| `SubscribeVuLevels` is supported. | It is the primary source. The polling fallback stays as a safety net only. |
| With chunksize 4096 the event rate was about **17–18 Hz at most**, whatever `max_rate` was set to. CamillaDSP sends at most one event per chunk. | The UI doesn't assume a rate; the store measures it (§4.8). See §3.4 for chunksize 512. |
| Capture values sometimes repeat across consecutive events while the playback values change. The two sides seem to update independently. | Harmless: each side is shown as it arrives. |
| The **first** `GetSignalLevelsSinceLast` on a new connection returns empty arrays (`[]`). Later calls return 2 channels. | The parser and store accept `[]` and treat it as "no data" (floor). |
| `GetChannelLabels` returns `null` for both sides. | Labels are fixed `L` / `R` in the UI. |
| An unknown command returns `reply: "Invalid"` with an `error` text. There is no `result` field. | `decode()` maps it to `CdspError('Invalid', error)`. When that answers `SubscribeVuLevels`, the store switches to polling. |
| `GetState` returns `"Running"`. `SubscribeState` exists. | Not used yet; possible later. |
| The silence value was **not observed**, because music was playing. | Anything below the floor is clamped. |
| The backend on :9090 sends `cdsp_location = {'host': '192.168.178.33', 'port': 1234}` on connect. | Step 3a confirmed on the live backend. |

### 3.2 Clip data (verified 2026-10-02)

```text
>> {"command": "GetClippedSamples"}
<< {"reply":"GetClippedSamples","result":"Ok","value":0}
>> {"command": "GetSignalPeaksSinceStart"}
<< {"reply":"GetSignalPeaksSinceStart","result":"Ok","value":{"playback":[0.42148796,0.42068827],"capture":[0.988678,0.988678]}}
>> {"command": "GetPlaybackSignalPeakSince", "value": 5.0}
<< {"reply":"GetPlaybackSignalPeakSince","result":"Ok","value":[-29.536194,-27.871536]}

# while a VU subscription is active on the same socket:
>> {"command": "GetClippedSamples"}
<< {"reply":"Invalid","error":"Only StopSubscription is accepted while streaming is active"}
```

| Finding | Consequence |
|---|---|
| `GetClippedSamples` returns **one integer for all channels**: the number of samples clipped at playback since start. It is the real clipping indicator, measured at the output. It is not part of `VuLevelsEvent`. | The store polls it and sets `levels.clipping` for 2 s on an increase. It is **not shown yet** (§7.2). |
| A subscribed socket rejects every command except `StopSubscription` (`Invalid`). The VU stream keeps running afterwards. | All queries need a **second connection**: `levels.svelte.ts` uses `vu` (subscription) and `query`. |
| The counter only counts up. Resetting it (`ResetClippedSamples`) is a write command. | The UI **does not reset** it (read-only rule). It remembers the last value. The first value after a (re)connect only sets the baseline; a lower value (CamillaDSP restarted) becomes the new baseline. |
| `GetSignalPeaksSinceStart` returns **linear amplitude (1.0 = full scale), not dB**, unlike all level commands. | Not used. If it is shown later, convert with `20·log10(x)`. |
| `GetProcessingLoad` returns `0.09` (chunksize 4096) and at most `0.026` (chunksize 512). | The extra connections cost nothing noticeable. |

### 3.3 Spectrum (new in CamillaDSP 5, verified 2026-10-02)

This is **not part of the meter scope**. It is recorded here for a possible later "spectrum" view,
which would use the same `camilladsp/` module.

The API comes from `camilladsp` 5.0.0 (`spectrum.py`, `client.spectrum`). The request value is the
same for both commands:

```json
{ "side": "playback" | "capture", "channel": null | 0 | 1,
  "min_freq": 20, "max_freq": 20000, "n_bins": 32, "max_rate": 15 }
```

`max_rate` is used by `SubscribeSpectrum` only. It is optional; without it CamillaDSP pushes at
its natural rate.

| Command | Reply value | Notes |
|---|---|---|
| `GetSpectrum` | `{ frequencies: number[n_bins], magnitudes: number[n_bins] }` | one snapshot; answers in about 1 ms |
| `SubscribeSpectrum` | no value; then a stream of `SpectrumEvent` with the same payload | an active subscription has the same rule as for VU: only `StopSubscription` is accepted on that socket |

Sample frames:

```text
>> {"command":"GetSpectrum","value":{"side":"playback","channel":0,"min_freq":20,"max_freq":20000,"n_bins":8}}
<< {"reply":"GetSpectrum","result":"Ok","value":{"frequencies":[20.0,53.653915,143.93713,386.13956,1035.8949,2778.991,7455.1875,20000.0],"magnitudes":[-76.47815,-47.469894,-42.605133,-46.245956,-47.504383,-56.374046,-66.85071,-114.85829]}}
>> {"command":"SubscribeSpectrum","value":{"side":"capture","channel":null,"min_freq":20,"max_freq":20000,"n_bins":4}}
<< {"reply":"SubscribeSpectrum","result":"Ok"}
<< {"reply":"SpectrumEvent","result":"Ok","value":{"frequencies":[20.0,200.0,2000.0,20000.0],"magnitudes":[-65.728195,-30.485989,-37.3023,-56.434547]}}
```

| Finding | Consequence for a spectrum view |
|---|---|
| The bins are **logarithmically spaced** and include both edges: `min_freq` and `max_freq` are the first and last bin (4 bins over 20 Hz–20 kHz → 20 / 200 / 2000 / 20000). | The values can be plotted directly on a log-frequency axis, one bar per bin, with no client-side rebinning. |
| The magnitudes are in **dB**, roughly between -120 and -30 here. The reference (dBFS per bin or not) is not documented. | Use a relative scale, for example -100…-20 dB, tuned by eye. Do not label it dBFS. |
| `channel: null` or omitted averages all channels. `0` / `1` selects one channel. A wrong channel gives `InvalidRequestError` "Channel 5 out of range (2 channels available)". | For a stereo display, use two subscriptions (one per channel) on **two sockets**, or `null` for a single mono-sum display. |
| The natural event rate was about **21.5 Hz** (chunksize 4096). `max_rate: 30` → 21.5 Hz, `max_rate: 10` → 9.5 Hz. | Use `max_rate` of about 15 to save CPU on the display. |
| The payload grows with `n_bins`: 512 bins ≈ 11 KB per message, which at 21 Hz is about 240 KB/s per client. | Keep it to 32–64 bins (under 1.5 KB per message). |
| Validation: `min_freq` must be > 0 and < `max_freq`; `n_bins` must be ≥ 2. All these errors come as `result: "InvalidRequestError"` with a `message`. | `protocol.ts` handles these like any other error result. |
| A `max_freq` above Nyquist (30 kHz at 44.1 kHz) is **accepted**. The top bins then hold meaningless low values (-118 dB). | Limit `max_freq` to 20 kHz on the client side. |
| The **first** request for a side returned `InvalidRequestError` "No audio data available". All later requests succeeded, also on a new connection after 15 s idle. The analyzer probably starts buffering a side when it is first asked for. | Treat "No audio data available" as **temporary**: show an empty spectrum and retry after about 500 ms. |
| A capture subscription on an idle connection sent its first event after 53 ms. | Startup delay is negligible. |

### 3.4 Timing: buffer, chunk and event rate (verified 2026-10-05)

```text
>> {"command": "GetBufferLevel"}
<< {"reply":"GetBufferLevel","result":"Ok","value":2061}
>> {"command": "GetConfigJson"}
<< {"reply":"GetConfigJson","result":"Ok","value":"{\"title\":\"Flat\",...,\"devices\":{\"samplerate\":44100,\"chunksize\":512,...}}"}   (about 1.7 KB)
```

| Setting | Chunk | Playback buffer (`GetBufferLevel`) | Meter ahead of the sound |
|---|---|---|---|
| chunksize 4096 (until 2026-10-05) | 93 ms | about 19,800–20,200 frames = **456 ms** | about 0.3–0.45 s |
| chunksize 512 (set by the user) | 11.6 ms | about 2,200 frames = **50 ms** | about 0–10 ms |

CamillaDSP measures a level when it processes a chunk; the audio is heard only after the
playback buffer. That is why the meters ran early with the large buffers, and why the store now
delays them (§4.8).

Event rate with chunksize 512 (`SubscribeVuLevels`, 3 s each):

| `max_rate` | Events | Median gap |
|---|---|---|
| 25 | 21.0 Hz | 48 ms |
| **30** | **22.0 Hz** | 46 ms |
| 40 / 50 / 60 | 31 / 31 / 33 Hz | 45 ms (events in pairs) |
| 0 (uncapped) | 60 Hz | 0.1 ms (bursts) |

CamillaDSP processes in bursts here (capture from stdin). Above 30, the extra events arrive in
pairs and don't make the movement smoother, so `max_rate` is **30**.

### 3.5 Release behaviour of `SubscribeVuLevels` (measured 2026-10-05)

The meaning of `release` is not documented. It was measured with two read-only subscriptions in
parallel for 25 s of music (`max_rate` 0, attack 10): release **300** (ours) and release **10**
(nearly raw). Release models were fitted to reproduce the slow series from the fast one:

| Model | RMS error (capture / playback) |
|---|---|
| **exponential on amplitude, τ = 300 ms** | **1.21 / 1.35 dB** (best) |
| exponential in dB, τ = 400 ms | 1.22 / 1.40 dB |
| exponential on amplitude, τ = 250 ms | 1.25 / 1.44 dB |

So `release` is most likely the time constant of an exponential release on the amplitude. The
dB model fits almost as well, so this is a good indication, not proof. On a dB scale it means a
nearly **constant fall of about 29 dB/s** (8.69 dB per time constant) after the music drops:

| Drop | Our meters now (≈ 29 dB/s) | Physical VU meter (IEC 60268-17) |
|---|---|---|
| 0 → -10 dB | ≈ 0.35 s | ≈ 0.15–0.2 s |
| 0 → -20 dB | ≈ 0.7 s | ≈ 0.3 s, needle almost at rest |
| full scale → rest | ≈ 2.3 s (66 dB scale) | ≈ 0.3 s (23 dB scale) |

Compared with meter types:

| Meter | Rise | Fall |
|---|---|---|
| VU meter | ≈ 300 ms to 99 %, about 1–1.5 % overshoot | ≈ 300 ms, roughly symmetric |
| our needle and bars now | ≈ 60 ms (attack 10 ms + update gap + transition) | ≈ 29 dB/s |
| PPM (e.g. DIN) | instant (about 10 ms) | ≈ 9–13 dB/s (20 dB in 1.5–1.7 s) |
| our peak-hold marker on the bars | instant | held 1.5 s, then 20 dB/s |

The needle therefore rises about 5× too fast and falls about 2× too slow for a real VU feel;
it behaves like a quick digital RMS meter. The fix: the meters' own ballistics in the UI (§4.10).

## 4. Frontend design

### 4.1 Files

```
src/lib/camilladsp/
  protocol.ts          wire types, encode/decode, error mapping, payload checks (pure, no I/O)
  protocol.test.ts     vitest with recorded frames
  connection.svelte.ts CdspConnection: WebSocket lifecycle, handshake, serial requests,
                       subscriptions, reconnect with backoff ($state status)
  connection.test.ts   vitest with a fake WebSocket
  levels.svelte.ts     LevelsStore ($state) + app-wide `levels`; start()/stop(); subscription,
                       fallback poll, query poll (clip, buffer, config), delayed playout
  levels.test.ts       vitest with a fake WebSocket
  delay.ts             display delay from buffer level, samplerate and chunksize (pure)
  delay.test.ts        vitest
  peakhold.ts          peak-hold/decay logic, timestamp-driven (pure)
  peakhold.test.ts     vitest
  clip.ts              clipped-sample counter delta/baseline logic (pure)
  clip.test.ts         vitest
  config.svelte.ts     CamillaDSP url resolution (env / backend event) + watchCdspUrl()
  config.test.ts       vitest
  fakesocket.testutil.ts  fake WebSocket shared by the tests
  index.ts             public exports for views and components

src/lib/vuscale.ts      shared meter calibration (range, ticks, zones, clip threshold)
src/lib/vuscale.test.ts vitest
src/lib/ballistics.ts    meter ballistics: VU needle, RMS bar, PPM fall rate (pure, one class with a mode)
src/lib/ballistics.test.ts vitest
src/lib/meterfps.svelte.ts  redraws per second: backend event `meter_fps`, `?meter_fps=` in the url (§4.11)
src/lib/meterfps.test.ts vitest
src/lib/meterframes.ts   the animation frames of all meters, limited to that rate (§4.11)
src/lib/meterframes.test.ts vitest
src/components/VuBar.svelte     vertical led-style bar, one channel
src/components/VuScale.svelte   dB labels next to the bars
src/components/VuNeedle.svelte  analog needle meter, one channel
src/views/Levels.svelte         the view: meters, L/R captions, IN/OUT selector
```

Files whose names end in `.svelte.ts` use runes (`$state`). Vitest runs in node, where Svelte
compiles them for the server and `$effect` never runs. The store therefore uses plain callbacks
(`watchCdspUrl`) instead of effects.

### 4.2 Calibration (`lib/vuscale.ts`)

One calibration for all meters, so the bars and the needle always read the same:

| Constant | Value | Meaning |
|---|---|---|
| `METER_MIN` / `METER_MAX` | **-60 / +6 dBFS** | scale range, linear in dB. Like the CamillaDSP GUI it goes past full scale, so overs stay visible; 0 dBFS sits at 91 %. |
| `METER_TICKS` | +6, 0, -6, -12, -20, -30, -40, -60 | labelled ticks (`formatDb`: "+6") |
| `METER_MINOR_TICKS` | +3, -3, -9, -15, -25, -35, -50 | unlabelled ticks on the needle face |
| `METER_YELLOW` / `METER_RED` | -12 / -3 dBFS | color zones |
| `METER_CLIP` | **-0.1 dBFS** | PEAK LED threshold: a peak at full scale |

`meterFraction(db, min, max)` maps a level to 0…1, clamped; NaN and silence give 0.

### 4.3 Component `VuBar.svelte`

| Prop | Default | Meaning |
|---|---|---|
| `level` | required | RMS level in dBFS |
| `peak` | required | peak level in dBFS, as reported; held here |
| `ballistics` | `'rms'` | how the bar follows the level (§4.10); set by the view |
| `min` / `max` | `METER_MIN` / `METER_MAX` | scale range |
| `label` | none | channel label below the bar (`L` / `R`) |
| `height` / `width` | 400 / 28 px | the view uses height 300 |

- **Bar:** a fixed vertical gradient (green, yellow from `METER_YELLOW`, red from `METER_RED`)
  with led-like segment gaps. A dark mask covers the unlit part, driven by
  `transform: scaleY(...)`, so updates cause no layout work. The bar follows the level with the
  RMS ballistics (§4.10).
- **Peak marker:** a white line at the peak-hold position (`PeakHold` as a PPM: held 1.5 s, then
  falls at 11.8 dB/s).
- One loop drives both (`meterFrames`, §4.11), only while either is moving on the scale.

`VuScale.svelte` prints `METER_TICKS` with the same height, so the labels line up with the bars.

### 4.4 Component `VuNeedle.svelte`

An analog needle meter in SVG (view box 200×130): cream face, scale arc, red arc from
`METER_RED`, ticks and labels from §4.2, "dB" in the middle, a dark bezel over the pivot with a
PEAK LED.

| Prop | Default | Meaning |
|---|---|---|
| `level` | required | RMS level in dBFS, drives the needle |
| `peak` | required | peak level in dBFS, drives the PEAK LED |
| `ballistics` | `'vu'` | how the needle follows the level (§4.10); set by the view |
| `min` / `max` | `METER_MIN` / `METER_MAX` | scale range, the same calibration as `VuBar` |
| `peakWarn` | `METER_CLIP` (-0.1 dBFS) | PEAK LED threshold |
| `peakHoldMs` | 1500 | how long the PEAK LED stays on after the peak dropped below the threshold |
| `label` | none | label in the bezel (the view shows L/R above the meter instead) |
| `width` | 160 | px, or a CSS width such as `'100%'`; the height follows from the 200:130 aspect ratio |

- **Needle:** rotates ±48° around a pivot below the face (`transform-box: view-box`), linear in
  dB like the bars, moved by the VU ballistics (§4.10) on animation frames while it moves.
- **PEAK LED:** on while the peak is ≥ `peakWarn` and `peakHoldMs` after. At -3 dBFS (the
  first value) it was almost always on with the input, because mastered music peaks at about
  -0.5 dBFS. At -0.1 dBFS it stays off unless the signal reaches full scale.
- **Ballistics:** a needle with ≈ 1.5 % overshoot, **120 ms** up and down (§4.10), faster than
  the 300 ms VU standard so it moves with the beat. Before, it followed CamillaDSP's smoothing
  and rose about 5× too fast and fell about 2× too slow for a VU meter (§3.5).
- **History:** the first version had a classic VU scale (-20…+3 VU, deflection proportional
  to voltage, 0 VU = -18 dBFS). It was dropped: mastered music pinned the needle on capture
  (-15 dBFS already reads +3 VU), while the bars and the CamillaDSP GUI showed a healthy level.

### 4.5 Levels store (`levels.svelte.ts`)

- `class LevelsStore`, with the app-wide instance `levels`:
  - `$state`: `playback` and `capture` (each `{ rms: [L, R], peak: [L, R] }` in dBFS),
    `clipping`, `source` (`'subscription' | 'polling' | null`) and `delay` (§4.8);
  - getters `status`, `version`, `lastError` of the levels connection.
- `start()` / `stop()` are counted, so several views can use the store. `dispose()` is for HMR
  and tests.
- Two `CdspConnection`s:
  - `vu`: `SubscribeVuLevels` (`max_rate` 30, attack 10, release 10); on `Invalid` it falls back
    to polling `GetSignalLevelsSinceLast` every 40 ms. Subscribes again after every reconnect;
    when CamillaDSP ends or refuses the stream (`ProcessingStopped`, `ProcessingNotRunningError`)
    it retries after 2 s.
  - `query`, once per second: `GetClippedSamples` (→ `ClipCounter` → `clipping` for 2 s),
    `GetBufferLevel`, and `GetConfigJson` on (re)connect and every 10 s.
- `FLOOR = -100` dB. Values below it, non-finite values and missing channels become `FLOOR`.
  **No upper clamp**: overs are kept, the meters clamp to their own scale.
- Drops to `FLOOR` when the connection is lost, on `stop()`, and when the stream ends; pending
  delayed events are dropped then.
- Drops to `FLOOR` too when no level event arrives for `staleMs` (500 ms) plus the display delay,
  and subscribes again. CamillaDSP doesn't end a subscription when it stalls: on the USB source the
  pc stops sending, `stop_on_inactive: false` keeps CamillaDSP running (state `Stalled`), the open
  subscription gets no more events and the meters froze at the last chunk. A new subscription does
  get events while stalled (`playback_*` empty, `capture_*` -200 dB; measured on the Pi, CamillaDSP
  5.0.0). When the new one stays silent as well, the next try waits `retryDelay` (2 s).
- **Repeated values count as stale too** (step 16, done 2026-11-23). On the live system the stall doesn't
  always end the events: the subscription keeps sending events with exactly the same levels, so
  every event re-armed the stale timer and the meters stayed frozen at the last chunk.
  - Only an event whose levels **differ** from the previous event (any of `playback_rms`,
    `playback_peak`, `capture_rms`, `capture_peak`, compared on the raw values from
    `asSignalLevels`, before `toChannels`) counts as fresh: it re-arms the stale timer, resets the
    stale count and is shown. The first event after a (re)subscribe or reset always counts as fresh.
  - A repeated event doesn't re-arm the timer. While the levels are still showing it is shown as
    usual (a repeat within 500 ms is harmless); after the timer fired it is dropped, so a repeat
    can't bring the frozen level back. The levels return with the first event that differs.
  - When the timer fires and repeats did arrive in that time, the subscription is alive: drop to
    `FLOOR` and arm the timer again with `staleMs`, but **don't resubscribe** (that only gives the
    same repeats and churns the socket every `retryDelay`). Only when no event at all arrived does
    the existing path run (`FLOOR`, resubscribe, then `retryDelay`).
  - The same rule applies to the polling fallback: `GetSignalLevelsSinceLast` goes through
    `#apply` as well.
  - Accepted risk: a perfectly steady signal (digital silence, or a test tone whose period divides
    the chunk) can give bit-identical levels and is then shown as `FLOOR`. For silence that is the
    right reading; for a test tone the meters drop until the level changes. Music never repeats
    exactly, because the 10 ms attack/release keeps the values moving.

### 4.6 Url (`config.svelte.ts`)

1. `VITE_CDSP_URL`, if set (for example `ws://192.168.178.33:1234`): a development override.
2. Otherwise the backend event **`cdsp_location`** (§4.9). A loopback or wildcard host
   (`127.x`, `localhost`, `::1`, `0.0.0.0`) is replaced by the page's hostname.
3. Until that event arrives, the levels stay disconnected.

The `cdsp_location` handler is bound in `src/lib/backend/socket.ts` before `connect()`, and the
value is kept in the `camilladsp/` module, not in `hb`. `hb` stays reserved for two-way backend
state.

### 4.7 View `Levels.svelte`

> Since 0.6.0 split up (`docs/LAYOUT_TOGGLE_PLAN.md` §9): `views/LevelsBar.svelte` (the bars, classic
> layout), `views/LevelsVu.svelte` (the needles side by side, meters layout) and
> `components/LevelsSides.svelte` (the IN / OUT selector). The IN / OUT choice is in
> `lib/camilladsp/side.svelte.ts`, so it survives a layout switch. The stacked needles below are gone.

- `<Box title="levels">` in the slot of the Headphone view (§5).
- Prop `meter`: `'bar'` (two `VuBar`s, 300 px high, with `VuScale` between them) or `'needle'`
  (two `VuNeedle`s stacked, L and R captions above them, the meters 5 px from both edges of the
  box via `width="100%"`). `App.svelte` uses `meter="needle"`.
- **IN / OUT selector** at the bottom: two LEDs (IN at the top, OUT below) and a black button
  that toggles between them, built like the Room view. The selection is **local view state**:
  it is not sent to or stored in the backend, and it starts at OUT after a reload.
- Calls `levels.start()` in `onMount` (untracked: `start()` reads connection state that must not
  re-run an effect) and `levels.stop()` on destroy.
- Dimmed (`opacity: 0.4`) while `levels.status !== 'connected'`; hovering shows `lastError`.

### 4.8 Delay correction (`delay.ts`, `levels.delay`)

The meters are delayed so they stay in sync with what is heard, for any buffer, chunksize or
samplerate (§3.4):

```
playback = buffer + chunk/2 − (eventInterval/2 + UI_LATENCY_MS) + offset
capture  = playback + chunk                       (one chunk more: the processing step)
clamped to 0 … 1000 ms
```

| Term | Source |
|---|---|
| buffer | `GetBufferLevel` ÷ samplerate, every 1 s, smoothed (α 0.3). Measured, so it follows `target_level`, the device and rate adjust. |
| chunk/2 | the level covers a whole chunk; its middle is half a chunk back. Samplerate and chunksize come from `GetConfigJson`. |
| eventInterval/2 | the measured, smoothed gap between level events |
| `UI_LATENCY_MS` | 16 ms: one frame. The meters' ballistics lag by design (§4.10); that is not latency to correct. |
| offset | `VITE_CDSP_LEVEL_OFFSET_MS` (default 0, may be negative), e.g. for a DAC with known latency |

- Every level event gets a sequence number. Each side is shown after its own delay via a timer
  (at once when the delay is 0).
- A reset bumps a generation counter, so pending events are dropped. The sequence number keeps
  an older event from overwriting a newer one when the delay shrinks.
- After a reconnect of the query connection, the delay is 0 until it is measured again (it
  could be another CamillaDSP config). While only the query connection is down, the last delay
  is kept.
- Clip detection is not delayed: it is polled once per second anyway.

Measured live with chunksize 512: about **6 ms (OUT)** and **18 ms (IN)**. With chunksize 4096 it
would be about 440 ms.

### 4.9 Backend event `cdsp_location`

Changes in `backend/headbox/eventhandlers.py`:

- `CDSP_HOST` / `CDSP_PORT` are module constants. They default to `192.168.178.33` / `1234` and
  can be overridden with the env vars `HEADBOX_CDSP_HOST` / `HEADBOX_CDSP_PORT`. The backend's own
  `CamillaDSPConfigUpdater` uses the same constants, so there is one source of truth.
- The `connect` handler emits `cdsp_location` with `{ "host": str, "port": int }` to the client
  that connected, after the state push.
- The event is server → client only. There is no handler for it in the backend, and it is
  neither persisted nor part of `HeadBoxConfig`.

### 4.10 Meter ballistics (`lib/ballistics.ts`, step 15, implemented 2026-10-05)

Each meter has the rise and fall time of the physical meter it imitates. Only one meter set is
shown at a time, so there is **one implementation with a mode**: `MeterBallistics(mode, min, max)`.
The view sets the mode from its `meter` prop (`needle` → `'vu'`, `bar` → `'rms'`) and passes it
to the components as the `ballistics` prop.

| Meter part | Imitates | Rise | Fall | Model |
|---|---|---|---|---|
| **Needle** (`'vu'`) | needle meter; VU meter (IEC 60268-17) but faster, see below | **120 ms** to 99 % of a step (VU: 300 ms), overshoot **≈ 1.5 %** | **120 ms**, symmetric | `NeedleBallistics`: mass-spring on the **needle position** (0..1), ζ = 0.8, ωn from the step response; end stops at rest and full scale |
| **Bar body** (`'rms'`) | RMS meter with 300 ms integration | **300 ms** to 99 % of the power | 99 % of the power (**20 dB**) in **300 ms**, ≈ 67 dB/s | `RmsBallistics`: exponential averaging of the **power**, τ = 300 / ln 100 ≈ 65 ms, no overshoot |
| **Bar peak marker** | PPM, IEC 60268-10 type I (DIN 45406) | instant | hold **1.5 s**, then **20 dB in 1.7 s** (11.8 dB/s, `PPM_FALL_DB_PER_SEC`) | `PeakHold` |
| **Needle PEAK LED** | over LED | instant at ≥ -0.1 dBFS | on for 1.5 s after the last over | unchanged |

Before, by comparison: needle and bars rose in ≈ 60 ms and fell at ≈ 29 dB/s (§3.5); the peak
marker fell at 20 dB/s.

Choices made while implementing (refining the plan):

- **Needle on the position, not the amplitude.** Our face is linear in dB, so a 1.5 % overshoot
  of the amplitude would be ≈ 0.13 dB, which you'd never see. On a physical meter the 300 ms and
  the overshoot are about the needle's own movement, so the simulation works on the position.
- **Bars on the power.** An RMS meter averages the mean square, so the 300 ms integration works
  on the power. In dB that is a fall of 20 dB in 300 ms (not 20 dB in 150 ms, as with the
  amplitude), which is less jumpy.
- **Subscription attack/release 10 ms**, so the store gets nearly raw levels. Checked live:
  `release` smooths the **peaks too** (with release 300 they read on average 1.4–1.5 dB and up
  to 7 dB higher), so release 10 also gives the peak marker and the PEAK LED the real peaks.

How it runs:

- Pure and timestamp-driven like `PeakHold`: `step(levelDb, dtMs)` returns the position;
  the needle integrates in 1 ms sub-steps, the RMS average is exact for any step. So the result
  doesn't depend on the frame rate (tested at 30, 60 and 144 fps).
- The components request frames (since step 17 through `meterFrames`, §4.11) only while the meter
  moves, and stop when `settled()`. The 30 ms CSS transitions are gone; the simulation interpolates.
- Delay correction (§4.8): the meters' own lag is the intended behaviour, not latency to
  correct, so `UI_LATENCY_MS` is now just the frame (16 ms).
- Tests (`lib/ballistics.test.ts`, 17): rise to 99 % in 300 ms, overshoot 1–2 % (needle) and none
  (bar), fall times, end stops, settling, silence and invalid input, frame-rate independence,
  and both modes of `MeterBallistics`.

**Needle at 120 ms instead of 300 ms (2026-10-09; 90 ms was also tried, 120 ms was kept).** With the VU standard the needle visibly
lagged the beat, while it felt on time before. That lag is inherent to a VU meter and can't be
corrected with the delay (§4.8 can only hold levels back, and with 512 buffers there is only
≈ 6 ms to give up):

| Needle | 50 % of a step | 90 % | 99 % | 80 ms burst -30 → -6 dB reaches |
|---|---|---|---|---|
| 300 ms (VU standard) | 114 ms | 228 ms | 300 ms | -20 dB |
| **120 ms (now)** | **≈ 46 ms** | ≈ 91 ms | 120 ms | higher, closer to the burst |
| 90 ms (tried, not kept) | ≈ 34 ms | ≈ 68 ms | 90 ms | closer still |

`NEEDLE_INTEGRATION_MS` sets it; `new NeedleBallistics(300)` gives the VU standard (the tests
check both). The bars stay at 300 ms: they are within 3 dB of a step after 46 ms, so they don't
lag noticeably.

The feel still has to be judged on the display; each meter has one constant to tune
(`NEEDLE_INTEGRATION_MS`, `INTEGRATION_MS`, `NEEDLE_DAMPING`, `PPM_FALL_DB_PER_SEC`).

### 4.11 Redraw limit and switching the meters off (step 17, implemented 2026-12-28)

A user reported a high CPU load with the meters active, on a Pi 3B with a local display, where the
browser and CamillaDSP share the CPU. CamillaDSP sends about 22 level events per second, but the
ballistics (§4.10) move the meters on **every** animation frame, 60 per second. During music they
never settle, so the loop never stops.

**Setting:** `HEADBOX_METER_FPS` in `/etc/headbox/headbox.conf`, read once by the backend.

| Value | Meaning |
|---|---|
| `1` … `60` | at most this many redraws per second; default **30** |
| `0` | meters off: no redraws and no connections to CamillaDSP |
| above 60 | 60, with a warning in the log |
| negative, or not a whole number | 30, with a warning in the log |

There is no separate value for "connected, but no redraws": it would use CPU for a meter that looks
broken.

- **Event `meter_fps`** (backend → UI only, on connect, a number). It is sent before
  `cdsp_location`, so the UI knows it before it can connect to CamillaDSP. It is a setting of the
  installation, not part of the state or a preset. A backend that doesn't send it: 30.
- **`?meter_fps=15`** in the page url overrides it for that screen, with the same values: for example
  the local display slower than a pc, or off (`0`) on one screen. An invalid value is ignored, with
  a console warning.
- **Off:** the views don't call `levels.start()`, so neither the level nor the query connection is
  opened. The title reads "levels off", the meters are at rest and dimmed, and the IN / OUT button is
  disabled.
- **One limiter for all meters** (`meterFrames`): left and right are drawn in the same frame. With a
  limit each they could take turns, and the browser would paint twice as often.
- **A timer between redraws.** Requesting every frame and skipping most of them still wakes up the
  browser at the display's rate, so the next frame is only requested about 17 ms before it is due.
- **Rates that don't divide the display's rate** (25 on 60 Hz) are right on average, with slightly
  uneven steps. 60, 30, 20 and 15 are even.
- **Off the scale the bars stop.** The peak marker falls on to `FLOOR` (-100 dB), up to 3.4 s after it
  left the scale at -60 dB. The loop now stops at the bottom of the scale, and levels that stay
  below it start no frames. This always applies, whatever the limit.
- **The peak marker is only drawn by the loop**, no longer directly on every level event, which came
  on top of the limit.
- The delay correction (§4.8) still counts one 16 ms frame. At a low limit the meters lag a bit more,
  on average half a redraw interval (17 ms at 30, 33 ms at 15). Not corrected.

Measured on a Pi 5 with music playing: headless Chromium (all its processes), 4 to 5 s per run, in %
of one core. The runs vary by several percent, so these are indications:

| Redraws per second | Bars | Needles |
|---|---|---|
| before (60) | 25–27 | 24–33 |
| 30 | 16–19 | 18–21 |
| 15 | 10–16 | 11–18 |
| 0 (off) | 5 | 6 |

The style recalculations are exact: 30, 20 and 15 per second at those limits, and nothing else on
the page changes. Not measured on a Pi 3B yet; 15 or 20 is the advice there.

## 5. Layout

The layout is pixel-tuned for 1920×550, and there are already 10 boxes, each 200 px wide plus
20 px margin. An 11th box of standard width does not fit.

- The Headphone view (a local-only placeholder) is commented out in `App.svelte`, and the
  Levels view **takes its slot**. No box moves. Verified with 1920×550 screenshots in headless
  Chrome, before and after.
- On a 1920 px screen the box is about 170 px wide (the row shrinks to fit). The needle meters
  are 160 px wide there, 5 px from both edges, and grow with the box on a wider display.
- The IN/OUT button lines up with the ON buttons of the neighbouring boxes.

## 6. Decisions

1. **Placement:** in the Headphone slot; Headphone is commented out for now (§5).
2. **What the meters show:** the RMS level, with a peak indicator: a peak-hold marker on the
   bars, a PEAK LED on the needle.
3. **Calibration:** -60…+6 dBFS, linear in dB, shared by all meters (§4.2). The scale first ended
   at 0 dBFS; +6 was added like the CamillaDSP GUI.
4. **Meter style:** `<Levels meter="bar" | "needle">`; the app uses `needle`.
5. **IN / OUT:** selectable in the view, local only (§4.7).
6. **Clip indicator:** the PEAK LED on the needle lights at full scale (-0.1 dBFS). The store's
   clipped-sample detection (`levels.clipping`) is not shown yet (§7.2).
7. **Subscription:** `max_rate` 30, attack 10 ms, release 10 ms (§3.4); the ballistics are in the UI (§4.10).
8. **Sync:** the meters are delayed by the measured playback buffer (§4.8). The user also lowered
   the CamillaDSP buffers to 512, which lowers the latency of all audio.
9. **Redraw limit:** 30 per second by default, set by the backend, per screen in the url; 0 is fully
   off, without connections (§4.11).

## 7. Implementation

### 7.1 Steps

| # | Step | Files | Verification |
|---|---|---|---|
| 1 | ~~Verify the protocol against the running CamillaDSP~~ **done** | none | §3.1 |
| 2 | ~~Protocol types, encoder and decoder~~ **done** | `camilladsp/protocol.ts` | `npm test` |
| 3a | ~~Backend event `cdsp_location`~~ **done** | `backend/headbox/eventhandlers.py` | test client receives `{host, port}` on connect, env override works |
| 3b | ~~Url config: env override, `cdsp_location` handler, loopback substitution~~ **done** | `camilladsp/config.svelte.ts`, `backend/socket.ts`, `.env.example` | `npm test`, `npm run check` |
| 4 | ~~Connection class~~ **done** | `camilladsp/connection.svelte.ts` | `npm test`; live read-only check |
| 5 | ~~Levels store~~ **done** | `camilladsp/levels.svelte.ts`, `index.ts` | `npm test`; live read-only check |
| 5b | ~~Clip detection~~ **done** (store only) | `camilladsp/clip.ts`, `levels.svelte.ts` | `npm test` |
| 6 | ~~Peak-hold logic~~ **done** | `camilladsp/peakhold.ts` | `npm test` |
| 7 | ~~`VuBar` + `VuScale`~~ **done** | `components/VuBar.svelte`, `components/VuScale.svelte` | live screenshots |
| 8 | ~~`Levels` view in the Headphone slot~~ **done** | `views/Levels.svelte`, `App.svelte` | 1920×550 screenshots before/after |
| 11 | ~~Needle meter~~ **done** | `components/VuNeedle.svelte` | preview with fixed levels, live screenshots |
| 12 | ~~IN / OUT selection (store keeps both sides)~~ **done** | `levels.svelte.ts`, `views/Levels.svelte` | live screenshots of both sides |
| 13 | ~~Shared calibration -60…+6 dBFS, PEAK LED at full scale~~ **done** | `lib/vuscale.ts`, `VuBar`, `VuScale`, `VuNeedle` | side-by-side preview; live capture levels |
| 14 | ~~Delay correction, `max_rate` 30, 30 ms transitions~~ **done** | `camilladsp/delay.ts`, `levels.svelte.ts`, `protocol.ts`, `.env.example` | `npm test`; live: 6 / 18 ms |
| 15 | ~~Meter ballistics in the UI~~ **done** (§4.10), one class with a mode set by the view: subscription attack/release 10 ms; needle as VU meter (300 ms up and down, ≈ 1–1.5 % overshoot); bar body as 300 ms RMS meter (symmetric); peak marker as PPM (hold 1.5 s, 11.8 dB/s) | `lib/ballistics.ts` + test, `VuNeedle`, `VuBar`, `peakhold` options, `levels.svelte.ts` | `npm test` (17 ballistics tests); live screenshots; the feel is to be judged on the display |
| 16 | ~~Stale on repeated values (§4.5)~~ **done**: keep the raw levels of the last event; a repeat doesn't re-arm the stale timer and is dropped once stale; on stale with repeats arriving: `FLOOR` and re-arm, no resubscribe. Update the module comment | `camilladsp/levels.svelte.ts`, `levels.test.ts` | `npm test`: repeats for > `staleMs` + delay → `FLOOR`; a repeat after that stays `FLOOR`; a differing event shows again; no `StopSubscription`/resubscribe while repeats arrive; no events at all still resubscribes; polling repeats → `FLOOR`. Live: stop the USB source on the pc, meters drop within ~0.5 s |
| 17 | ~~Redraw limit, meters off, no redraws off the scale (§4.11)~~ **done** | backend `settings.py`, `installation.py`, `eventhandlers.py`; UI `lib/meterfps.svelte.ts`, `lib/meterframes.ts`, `VuBar`, `VuNeedle`, `LevelsSides`, `LevelsBar`, `LevelsVu`, `peakhold.ts`, `backend/socket.ts` | `npm test`, `pytest`; live in headless Chromium: redraws per second, connections, CPU |
| 9 | Fake level source for development: `VITE_CDSP_FAKE=1` feeds the store with generated levels, so no CamillaDSP is needed | `camilladsp/levels.svelte.ts` | UI works offline |
| 10 | Documentation | `CLAUDE.md` (Architecture: the `camilladsp/` module and its read-only rule; Known gaps) | review |

`npm run check` must report 0 errors and 0 warnings after every step. Status 2026-10-05:
148 tests pass.

### 7.2 Open points

- **Judge the ballistics on the display** (§4.10): the needle at 120 ms (90 ms was also tried), the bars as
  a 300 ms RMS meter, the peak marker as a PPM. Each has one constant to tune if the feel is off.
- **Real clipping on OUT:** let the PEAK LED also light on `levels.clipping` (CamillaDSP's
  clipped-sample counter) when OUT is selected.
- **Persist the selections** (`meter`, IN/OUT) in the backend, like the other settings.
- **Redraw limit on a Pi 3B** (§4.11): measure the CPU load at 30, 20 and 15 with a local display.
- **Headphone view:** decide where it goes once it is more than a placeholder.

## 8. Testing against the live system

- All commands used are read-only, so the meters are safe to run against the live CamillaDSP at
  `192.168.178.33:1234`. The rule in CLAUDE.md about not emitting audio-affecting events applies
  to the headbox backend and is not affected.
- Check that the extra websocket clients don't disturb moOde or CamillaDSP over a longer
  playback session. Watch CamillaDSP's log for warnings and listen for dropouts.
- Check that several open UIs (display and a desktop browser) each get levels.
- Check the sync by ear after changing the CamillaDSP buffers or samplerate; `levels.delay`
  shows the delay in use.

## 9. Out of scope / later

- The rate monitor and a processing state indicator (`GetState` / `SubscribeState`). The same
  module makes these cheap to add.
- A spectrum view based on `SubscribeSpectrum` (CamillaDSP 5). The API and its behaviour on the
  live system are documented in §3.3. It would need its own socket for each subscription.
- Showing the headbox backend connection state. This is already listed in Known gaps.
- Any write commands to CamillaDSP from the UI. These are excluded by design (§2).
