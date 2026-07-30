# Jami Plugin — Two-Way Call Test Walkthrough

Covers `todo_turjo.md` Task 7. Goal: confirm the `AcousticRelay` plugin
actually injects/decodes FSK data on a real live Jami call, in both
directions, without needing two physical phones.

## Why no physical devices are needed

`jami_plugin` taps `CallMediaHandler`'s direct `AVFrame*` access — it
modifies the digital audio samples inside the call pipeline itself, not
speaker/mic acoustic coupling like the Python `core/`. So a **self-call
between two local Jami accounts on the same daemon** exercises the exact
same code path (`notifyAVFrameSubject` → `AcousticRelayObserver::update` →
`injectFsk`/`collectSamples`) as a call between two real phones. Two
physical devices are only needed to validate real-network/real-codec
conditions (packet loss, jitter, actual Opus re-encoding) — not to prove
the plugin wires up correctly.

**Confirmed available in this WSL Ubuntu install**: WSLg provides both a
display (`DISPLAY=:0`, `WAYLAND_DISPLAY=wayland-0`, weston running) and
audio (`pulseaudio` via the WSLg RDP sink/source) — a GUI Jami client
(`/usr/bin/jami`, package `jami`) can actually open and place calls here,
not just headless D-Bus.

## Prerequisite: run this in ONE continuous terminal

Important lesson learned while validating this walkthrough: driving the
daemon through many separate one-off `wsl.exe -e bash -c "..."` calls from
the Windows host is unreliable — the WSL VM/session state (and the D-Bus
session bus with it) can be torn down between invocations, silently
killing `jamid` mid-sequence (`Caught signal Hangup, terminating...` in
`/tmp/jamid.log` if that happens). **Open a real WSL terminal
(`wsl` or the Ubuntu app) and keep it open for the whole test** — don't
split the steps across separate host-side exec calls.

## Step-by-step (D-Bus, no GUI needed)

All commands below were run and verified against the rebuilt plugin
(after the Task 6 audio-format fix) in this environment; a call between
two local accounts reached `CALL_STATE: CURRENT` on both sides.

```bash
# 1. Start the daemon (foreground in its own terminal, or backgrounded
#    with setsid so it survives — plain `&` alone is not enough, a bare
#    background job still dies on SIGHUP when the shell exits):
setsid nohup /usr/libexec/jamid -p > /tmp/jamid.log 2>&1 < /dev/null &
sleep 3

# 2. Sign + (re)install + load the plugin (repeat the sign step any time
#    mediaHandler/*.cpp or acoustic_relay/*.h changes):
cd ~/jami-plugins-src/SDK
.venv/bin/python3 ./certKey.py --plugin sign \
  --issuer ../certificate/AcousticRelay \
  --path "/mnt/e/Competitions/Acoustic-Voice-Call-Data-Relay/jami_plugin/build/AcousticRelay.jpl" \
  "/mnt/e/Competitions/Acoustic-Voice-Call-Data-Relay/jami_plugin/build/AcousticRelaySigned"

gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.installPlugin \
  "/mnt/e/Competitions/Acoustic-Voice-Call-Data-Relay/jami_plugin/build/AcousticRelaySigned.jpl" true

gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.loadPlugin \
  "$HOME/.local/share/jami/plugins/AcousticRelay"

# 3. Create two local test accounts (skip if you already have two —
#    `getAccountList` shows what's on disk from prior runs):
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/ConfigurationManager \
  --method cx.ring.Ring.ConfigurationManager.addAccount \
  '{"Account.type":"RING","Account.alias":"AliceTest"}'
# -> prints Alice's accountId

gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/ConfigurationManager \
  --method cx.ring.Ring.ConfigurationManager.addAccount \
  '{"Account.type":"RING","Account.alias":"BobTest"}'
# -> prints Bob's accountId

# 4. Wait for both to hit REGISTERED (usually a few seconds; can take
#    longer right after a fresh daemon restart before DHT/ICE settles —
#    poll rather than assume a fixed sleep is enough):
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/ConfigurationManager \
  --method cx.ring.Ring.ConfigurationManager.getVolatileAccountDetails "<ALICE_ID>"
# look for 'Account.registrationStatus': 'REGISTERED'

# 5. Get Bob's callable URI (Account.username from getAccountDetails),
#    then place the call from Alice:
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/ConfigurationManager \
  --method cx.ring.Ring.ConfigurationManager.getAccountDetails "<BOB_ID>"
# note 'Account.username': '<BOB_URI>'

gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/CallManager \
  --method cx.ring.Ring.CallManager.placeCall "<ALICE_ID>" "<BOB_URI>"
# -> prints Alice's callId

# 6. Immediately check Bob's incoming call list and accept:
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/CallManager \
  --method cx.ring.Ring.CallManager.getCallList "<BOB_ID>"
# -> prints Bob's callId for the same call

gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/CallManager \
  --method cx.ring.Ring.CallManager.accept "<BOB_ID>" "<BOB_CALLID>"

# 7. Confirm both sides show CALL_STATE: CURRENT:
gdbus call --session --dest cx.ring.Ring --object-path /cx/ring/Ring/CallManager \
  --method cx.ring.Ring.CallManager.getCallDetails "<ALICE_ID>" "<ALICE_CALLID>"
gdbus call --session --dest cx.ring.Ring --object-path /cx/ring/Ring/CallManager \
  --method cx.ring.Ring.CallManager.getCallDetails "<BOB_ID>" "<BOB_CALLID>"
```

## Step-by-step (activating the plugin on the live call) — NOT YET VERIFIED

This is exactly where TODO Task 7 stops being confirmed and starts being
"next things to try" — reaching `CALL_STATE: CURRENT` was verified in this
session; toggling the plugin on that live call and observing a decode was
not yet reached (ran out of a stable window before the WSL session's
DHT/ICE state got flaky on a retry). Continue from here:

```bash
# 8. Check the plugin's media handler is registered (only meaningful once
#    a call exists — this returned empty in both attempts made so far in
#    this environment; first thing to re-check when you pick this up):
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.getCallMediaHandlers
# expect a non-empty list containing something like a numeric handler id

# 9. Toggle it on for BOTH call legs (mediaHandlerId from step 8, callId
#    from step 5/6 — one call per side since Alice and Bob are separate
#    accountId/callId pairs):
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.toggleCallMediaHandler \
  "<HANDLER_ID>" "<ALICE_CALLID>" true
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.toggleCallMediaHandler \
  "<HANDLER_ID>" "<BOB_CALLID>" true

# 10. On Bob's side, arm receive mode; on Alice's side, set the message
#     then send (preferenceMapHasKey only accepts "mode"/"message" —
#     see AcousticRelayMediaHandler.cpp):
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.setPluginPreference \
  "$HOME/.local/share/jami/plugins/AcousticRelay" "<BOB_ID>" "mode" "receive"

gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.setPluginPreference \
  "$HOME/.local/share/jami/plugins/AcousticRelay" "<ALICE_ID>" "message" "hello"
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.setPluginPreference \
  "$HOME/.local/share/jami/plugins/AcousticRelay" "<ALICE_ID>" "mode" "send"

# 11. Wait a few seconds for the FSK burst to play out over the call
#     audio (~1 preamble + sync + payload bits at 50 baud — budget
#     several seconds for a short message), then stop receiving:
gdbus call --session --dest cx.ring.Ring \
  --object-path /cx/ring/Ring/PluginManagerInterface \
  --method cx.ring.Ring.PluginManagerInterface.setPluginPreference \
  "$HOME/.local/share/jami/plugins/AcousticRelay" "<BOB_ID>" "mode" "stop_receive"

# 12. Check the result — there is no D-Bus getter for the decoded string
#     (gap fixed in this session: AcousticRelayMediaHandler.cpp now prints
#     it to stderr, so it shows up in the daemon log):
tail -f /tmp/jamid.log | grep "AcousticRelay:"
# expect either:
#   AcousticRelay: decoded message: "hello"
# or, if the audio-format guard tripped:
#   AcousticRelay: ERROR: unsupported audio format — got sample_rate=... format=...
# or a plain decode failure:
#   AcousticRelay: decode FAILED — empty/no valid frame recovered
```

## GUI alternative

If the D-Bus per-call plugin toggle above turns out to be finicky, the
GUI exercises the exact same "More Options (⋮)" per-call activation path
the original TODO called out, and WSLg has been confirmed to support it:

```bash
jami &        # opens the Jami GTK client window via WSLg
```

Set up two accounts (Settings → Add Account), call one from the other
inside the client, then use the call control bar's "More Options (⋮)"
menu to toggle the AcousticRelay plugin per-call, same as a real two-phone
setup would.

## Two-physical-device fallback

If self-call testing above surfaces something that only reproduces over a
real network path (packet loss, real Opus transcoding, NAT traversal),
fall back to the original plan: install the signed `.jpl` on two separate
Jami installs (two phones, or a phone + this WSL client), call between
them, and repeat steps 8–12 through the GUI's per-call plugin toggle.

## Known rough edges found while writing this

- `getCallMediaHandlers()` returned an empty list in both attempts made
  in this session, even once `getLoadedPlugins` confirmed the plugin was
  loaded and a call had reached `CURRENT` on one attempt. Not yet root
  caused — could be a timing issue (check right after the call goes
  `CURRENT`, not before), or the handler only appearing once
  `notifyAVFrameSubject` has actually fired at least once. First thing to
  check when resuming this test.
- A fresh daemon restart needs its accounts to re-register (DHT/ICE
  bootstrap) before `placeCall` reliably reaches the peer — poll
  `registrationStatus` rather than a fixed short sleep, and don't place
  the call within the first few seconds of daemon start.
- Losing the daemon to a stray SIGHUP is easy if it's backgrounded with
  plain `&` instead of `setsid nohup ... &` from a shell that later exits.
