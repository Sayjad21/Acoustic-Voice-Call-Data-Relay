# TODO v3: Jami Plugin Execution & Live Testing

This phase focuses entirely on troubleshooting why the Jami daemon is not invoking the `AcousticRelayMediaHandler` and finalizing the end-to-end live testing.

## Goal
Verify the plugin's `.so` is dynamically loaded by the `jamid` daemon, ensure `notifyAVFrameSubject` intercepts the live audio stream, and successfully transmit/receive a message between two Jami clients.

## Tasks

- [ ] **Task 1: Complete Daemon Kill and Log Monitoring**
  - **Context:** Jami consists of a UI and a background daemon (`jamid` or `dring`). Closing the UI often leaves the daemon running, which prevents new plugin binaries from being loaded into memory.
  - **Action:** 
    1. Run `killall -9 jami jamid dring 2>/dev/null` to forcefully terminate all Jami components.
    2. Start the daemon directly in a terminal to monitor its `stdout`/`stderr` during a call: `/usr/lib/jami/jamid -d -c` (path may vary; find the daemon executable).
    3. Look specifically for `[plugin]` logs indicating whether `AcousticRelay` was loaded and if `getCallMediaHandlerDetails` was requested.

- [ ] **Task 2: Fix MediaHandler Object Factory Registration**
  - **Context:** Jami loads C++ MediaHandlers using the `registerObjectFactory` API. If this is not done correctly, the plugin loads in the UI but the daemon cannot instantiate the audio interceptor.
  - **Action:** 
    1. Review the `HelloWorld` reference plugin (`plugins/HelloWorld/main.cpp`).
    2. Notice how it defines a struct with `create` and `destroy` function pointers, and passes it to `api->registerObjectFactory`.
    3. Currently, `AcousticRelay` only uses `api->manageComponent`. It *must* also register the factory so the daemon knows how to build the `AcousticRelayMediaHandler`.
    4. Rewrite `AcousticRelay/main.cpp` to correctly implement `registerObjectFactory`.

- [ ] **Task 3: Resolve Audio Format Sandboxing**
  - **Context:** If the plugin attaches to the stream, it must handle the specific `AVFrame` format Jami provides (usually `AV_SAMPLE_FMT_FLTP` or `AV_SAMPLE_FMT_S16`).
  - **Action:** 
    1. Monitor `/home/tawhidumar/acoustic_relay.log` to see if `ERROR: Unsupported audio format` is triggered.
    2. Ensure the `injectFsk` and `collectSamples` logic in `AcousticRelayMediaHandler.h` accurately modifies the buffer based on Jami's requested sample rate (usually 48000 Hz) and channel layout.

- [ ] **Task 4: Live Call Verification**
  - **Context:** The final test of the system.
  - **Action:** 
    1. Rebuild and redeploy the plugin.
    2. Start a call between two devices.
    3. Activate the plugin via the call's "More Options (⋮)" menu.
    4. Send the text "hello" and verify the receiver hears FSK tones and decodes the message.

## Troubleshooting Guide

**Issue: Plugin Settings appear, but audio is unaffected**
- **Cause:** The plugin is loaded by the UI for preferences, but the `CallMediaHandlerManager` failed to attach to the active call.
- **Fix:** You *must* activate the plugin specifically for the active call. Click the three dots (`⋮`) in the call control bar and toggle the extension ON.

**Issue: `dlopen` fails or symbol not found**
- **Cause:** Missing `extern "C"` on the factory functions, or missing `#include` dependencies.
- **Fix:** Ensure `createMediaHandler` and `destroyMediaHandler` have `C` linkage and match `JAMI_PluginCreateFunc` signatures.

**Issue: No logs appearing in `/home/tawhidumar/acoustic_relay.log`**
- **Cause:** The `AcousticRelayMediaHandler` constructor was never called.
- **Fix:** See Task 2. The daemon does not know how to construct your class. You must map it via `registerObjectFactory`.
