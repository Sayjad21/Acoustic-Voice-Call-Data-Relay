# Acoustic Relay — Jami Plugin TODO (Turjo)

Merged from `todo_v4.md` (build scaffolding + plugin entry point) and
`todo_v5.md` (WSL environment setup + live daemon load verification).
`todo_v2.md`/`todo_v3.md` predate this and are superseded — most notably,
`todo_v3.md`'s Task 2 diagnosis (missing `registerObjectFactory`) turned out
to be wrong; see Task 1 below for the real root cause.

## Part 1 — Build scaffolding + plugin entry point

- [x] **Task 0: Add build scaffolding** — done 2026-07-30.
  - Wrote `jami_plugin/CMakeLists.txt`: compiles `main.cpp` +
    `mediaHandler/AcousticRelayMediaHandler.cpp` into `libAcousticRelay.so`,
    requires `-DJAMI_DAEMON_SRC=/path/to/jami-daemon` (or env var) for the
    plugin SDK headers — not vendored in this repo. Links `libavutil` via
    pkg-config. Post-build step zips `.so` + `manifest.json` +
    `preferences.json` into `AcousticRelay.jpl` (flat layout — confirmed via
    `jamipluginmanager.cpp`'s `soPath` computation, no per-platform subdir).
  - Added missing `"id": "AcousticRelay"` to `manifest.json` — `PluginUtils`
    computes `soPath` as `rootPath/lib<id>.so`; without `id` that lookup
    would throw/fail.

- [x] **Task 1: Write `jami_plugin/main.cpp` — plugin entry point** — done
  2026-07-30.
  - **Correction, confirmed by reading the actual jami-daemon source**
    (`src/plugin/{jamiplugin.h,pluginmanager.cpp,callservicesmanager.cpp}`):
    `registerObjectFactory`/`createObject` has **no caller** anywhere in the
    daemon for `CallMediaHandler` — that factory path is dead for this
    handler type (this contradicts `todo_v3.md`'s diagnosis). `CallServicesManager`
    registers a `"CallMediaHandlerManager"` component manager unconditionally
    at daemon startup; a plugin just needs to call
    `api->manageComponent(api, "CallMediaHandlerManager", handlerPtr)` once
    with a heap-allocated `CallMediaHandler*`. Ownership transfers to the
    daemon on success (stored in a `CallMediaHandlerPtr`, destroyed on
    unload) — the plugin must NOT delete it again in its exit function.
  - Root cause of "settings appear, daemon never instantiates the handler"
    (per `progress.md`) really was just this: **no `main.cpp` existed at
    all**, so nothing ever called `manageComponent`.
  - Also found and fixed while cross-checking the real headers:
    - `AcousticRelayMediaHandler.cpp` compared `data.direction` to
      `"out"`/`"in"` string literals — `StreamData::direction` is actually a
      `bool` (`isReceived`; `false` = local/outgoing). Fixed to
      `if (!data.direction)`.
    - `AcousticRelayObserver::update()` took `AVFrame* frame` by value with
      `override`, but the real base (`Observer<AVFrame*>::update`) takes
      `AVFrame* const&` — signature mismatch, hard compile error under
      `override`. Fixed.
    - Code used `jami::StreamData` — `StreamData` is declared at global
      scope in `streamdata.h`, not inside `namespace jami`. Fixed to plain
      `StreamData`.
    - The `JAMI_PLUGIN_INIT_DYNAMIC(pname)` macro in `jamiplugin.h` doesn't
      expand to valid C++ for a function *definition* (wraps the whole
      `extern "C" ...` linkage-spec in outer parens — g++ rejects it).
      `main.cpp` defines `JAMI_dynPluginInit` by hand instead — same name
      (`JAMI_DYN_INIT_FUNC_NAME`), same `JAMI_PluginInitFunc` signature,
      which is all `dlsym`/`PluginManager` actually check.
  - Added `destroyMediaHandler` extern "C" function alongside the existing
    `createMediaHandler` in `AcousticRelayMediaHandler.cpp`, used only on the
    `manageComponent` failure path.
  - Verified via `g++ -fsyntax-only` against headers transcribed from the
    real jami-daemon source before a real build environment existed.

## Part 2 — WSL environment setup + live daemon load verification

All done and confirmed 2026-07-30, in a real Ubuntu 24.04.2 LTS WSL install.

- [x] **1. Install Jami** — `sudo apt install -y jami jami-daemon`, candidate
  `20231201.0~ds2-1` from Noble universe. Real daemon binary is at
  `/usr/libexec/jamid` (not `/usr/lib/jami/jamid` as originally guessed).

- [x] **2. Get jami-daemon source** — `git clone --depth 1
  https://github.com/savoirfairelinux/jami-daemon ~/jami-daemon-src`. Headers
  confirmed at `src/plugin/{jamiplugin.h,mediahandler.h,streamdata.h}` plus
  `src/observer.h` (one directory up from the other three). No ABI mismatch
  surfaced despite the apt daemon being a Dec-2023 snapshot vs. `master`
  headers — plugin loaded fine.

- [x] **3. Build deps** — `pkg-config`/`libavutil-dev` via apt, `libcorrect`
  built from source (`github.com/quiet/libcorrect`) and installed to
  `/usr/local/{lib,include}`. `pkg-config --modversion libavutil` →
  `58.29.100`.

- [x] **4. Build the plugin** — succeeded, but silently produced a broken
  `.jpl` at first: `AcousticRelay` is a `SHARED` library target, and GNU ld
  doesn't require every symbol to resolve at link time for a `.so` (unlike an
  executable) — so `cmake --build` reported success even though
  `libAcousticRelay.so` had 4 unresolved `correct_reed_solomon_*` symbols
  (`fec.h` includes `<correct.h>` but `CMakeLists.txt` never linked against
  `libcorrect`). Caught via `ldd -r libAcousticRelay.so | grep undefined`
  before it could fail later as a confusing runtime `dlopen` error. **Fixed**:
  added `find_library(CORRECT_LIBRARY correct REQUIRED)` +
  `target_link_libraries(... ${CORRECT_LIBRARY})` to
  `jami_plugin/CMakeLists.txt`. Rebuilt clean, `ldd -r` shows no undefined
  symbols, `ldd libAcousticRelay.so | grep correct` confirms `libcorrect.so`
  linked.

- [x] **5. Confirm daemon loads it** — done, with two real gaps beyond what
  was originally anticipated:
  1. **Plugin signing is mandatory, `force:true` doesn't skip it.** Calling
     `installPlugin` via D-Bus on the plain `.jpl` (manifest + preferences +
     `.so` only, no cert) returned `400` (`CERTIFICATE_VERIFICATION_FAILED`).
     `force` only bypasses the *validity* check on an untrusted/self-signed
     cert — if `<id>.crt` is missing from the archive entirely, install
     fails unconditionally. Fixed by cloning the real plugin SDK/signing
     tool — **`jami-plugins` lives on GitLab at
     `git.jami.net/savoirfairelinux/jami-plugins`, not GitHub** (a GitHub
     repo of the same name doesn't exist and prompts for credentials instead
     of a clean 404). Its `sign.md` + `SDK/certKey.py` gave the real
     workflow: generate a dev cert, issue a plugin cert from it (subject
     must match manifest `id`), sign the `.jpl` — produces
     `AcousticRelaySigned.jpl`. `installPlugin` on the signed file returned
     `0` (success).
  2. **Install succeeding doesn't mean loaded.** `installPlugin`'s auto-load
     path (`loadPlugins()`) only reloads plugins from a *persisted
     "previously loaded" preferences list* — on a fresh daemon with no prior
     state, that list is empty, so nothing loads even though install
     reported success and extracted files correctly to
     `~/.local/share/jami/plugins/AcousticRelay/`. Had to call `loadPlugin`
     over D-Bus explicitly with that path. Daemon logged
     `PLUGIN: load status - 1` and `getLoadedPlugins` then listed
     `/home/turjo/.local/share/jami/plugins/AcousticRelay`. **Confirmed
     loaded.**

  D-Bus (not the GUI client) was used throughout — `installPlugin`,
  `loadPlugin`, `getLoadedPlugins` on `cx.ring.Ring.PluginManagerInterface`
  worked without needing WSLg/a GUI window at all.

## Part 3

- [x] **6. Audio format verification** (`todo_v4.md` Task 3) — done 2026-07-30.
  - `fsk.h` hardcodes `SAMPLE_RATE = 48000`. Checked against the real
    jami-daemon source (`~/jami-daemon-src`, not just assumed):
    `AudioFormat::DEFAULT()` (`src/media/audio/audio_format.h:76`) is actually
    **`{16000, 1}`** — 16 kHz mono — and the runtime rate gets renegotiated
    per capture device, clamped to `[16000, 48000]`
    (`audiolayer.cpp:179: std::clamp(sample_rate, 16000u, 48000u)`). 48000 is
    the common case (matches `MONO()`/`STEREO()` = `DEFAULT_SAMPLE_RATE` =
    48000) but **is not guaranteed** — a device/codec negotiation to e.g.
    16000 or 32000 Hz would silently break `SAMPLES_PER_BIT`/Goertzel math
    with no error, since the observer never read `frame->sample_rate` at all.
  - Fixed in `AcousticRelayMediaHandler.h`: `update()` now checks
    `frame->sample_rate == SAMPLE_RATE` and `frame->format` is
    `FLTP`/`S16` once per observer, logs `ERROR: unsupported audio format`
    to stderr and refuses to modulate/demodulate on mismatch instead of
    silently producing garbage bits — matches this project's "fail loud,
    never silently deliver corrupted data" convention (same philosophy as
    the Python side's `fec_decode`/`unframe`).
  - `injectFsk`/`collectSamples` already handled both `AV_SAMPLE_FMT_FLTP`
    and `AV_SAMPLE_FMT_S16` correctly — confirmed correct, no change needed
    there.
  - Rebuilt clean (`cmake --build .`), `ldd -r` shows no undefined symbols,
    re-signed (`AcousticRelaySigned.jpl`) with the existing dev/plugin certs
    in `~/jami-plugins-src/certificate/`, reinstalled + reloaded over D-Bus —
    `getLoadedPlugins` confirms
    `/home/turjo/.local/share/jami/plugins/AcousticRelay` still loads fine
    after the fix.
  - **Not yet verified live**: what `frame->sample_rate` actually reads as
    on a real call on this machine (needs Task 7 to observe the stderr log
    or absence of the ERROR line).

- [~] **7. Live two-way call test** (`todo_v4.md` Task 4) — in progress
  2026-07-30, walkthrough written at
  `docs/jami_two_way_call_walkthrough.md`.
  - **Open question resolved:** WSLg in this environment has both
    display (`weston`, `DISPLAY=:0`) and audio (`pulseaudio` via WSLg's
    RDP sink/source) working, and `jami` (GUI client) is installed — a
    real two-account self-call doesn't need physical devices, since the
    plugin taps `AVFrame*` directly (digital), not acoustic coupling.
  - **Verified live in this session:** created two local test accounts
    over D-Bus, both reached `REGISTERED`, placed a call from one to the
    other, accepted it, both sides reached `CALL_STATE: CURRENT` — a real
    two-way Jami call was established end-to-end.
  - **Not yet verified:** actually toggling the AcousticRelay plugin on
    that live call and observing a decode. `getCallMediaHandlers()` came
    back empty in the attempts made — not root-caused yet, first thing to
    check when resuming (see walkthrough's "Known rough edges").
  - Found and fixed a real gap while preparing for this:
    `AcousticRelayMediaHandler.cpp`'s `stop_receive` path computed
    `last_decoded_` but never exposed it anywhere (comment said "emit...
    if applicable" — nothing did). There's no D-Bus getter for
    plugin-internal state, so added an stderr log line
    (`AcousticRelay: decoded message: "..."` /
    `AcousticRelay: decode FAILED — ...`) as the only currently-wired-up
    observation channel, needed to actually verify Task 7 by hand.
  - Also learned the hard way: driving `jamid` across many separate
    `wsl.exe -e bash -c` host-side invocations is unreliable — the WSL
    session/D-Bus bus can die between calls (`Caught signal Hangup,
    terminating...`), and a daemon backgrounded with plain `&` (no
    `setsid nohup`) dies as soon as its parent shell exits. Do the whole
    test in one continuous WSL terminal session — documented in the
    walkthrough.

## Notes / Risk Callouts

- The C++ headers under `acoustic_relay/` (`fsk.h`, `framing.h`, `fec.h`,
  `bitops.h`) mirror the Python `core/` modules but are a separate,
  independently-written implementation — don't assume they're kept in sync.
  `progress.md` states the C++ side uses 1200/2200 Hz tones and RS(255,223)
  — different from the Python side's 600/1200 Hz and RS with nsym=32
  default. Confirm this divergence is intentional (separate tuning for the
  live-call environment) and not just drift.
- `cnn_inference.h` and `semantic_compression.h` are forward-looking C++-side
  additions not yet mirrored in the Python `core/`.
