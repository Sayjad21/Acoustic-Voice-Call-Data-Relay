"""
app/cli.py — Command-line interface for acoustic data relay.

Usage:
    python -m app.cli send "your message here"
    python -m app.cli send --type gps "23.8103,90.4125"
    python -m app.cli send --type emergency safe
    python -m app.cli listen
    python -m app.cli listen --duration 30
    python -m app.cli test "hello"    # loopback test (no mic/speaker)

The send/listen commands are the acoustic-coupling proof:
run `listen` in one terminal, `send` in another, speaker near mic.
"""

import argparse
import sys
import os
import time
import numpy as np

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.framing import frame, unframe, MSG_TYPE_TEXT, MSG_TYPE_GPS, MSG_TYPE_EMERGENCY, MAX_PAYLOAD_SIZE
from core.fec import fec_encode, fec_decode
from core.modem import modulate, demodulate, bytes_to_bits, bits_to_bytes, DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE
from audio.calibration import prepend_calibration, strip_calibration_and_normalize

# Emergency code presets
EMERGENCY_CODES = {
    'safe': b'\x01',
    'need_help': b'\x02',
    'medical': b'\x03',
}


def _encode_payload(text: str, msg_type: str = 'text') -> tuple:
    """
    Encode a user-provided message into framed + FEC-protected bytes.

    Returns:
        (fec_bytes, msg_type_int) tuple.
    """
    if msg_type == 'emergency':
        key = text.lower().replace(' ', '_')
        if key in EMERGENCY_CODES:
            payload = EMERGENCY_CODES[key]
        else:
            # Use the text itself as the payload
            payload = text.encode('utf-8')
        type_int = MSG_TYPE_EMERGENCY
    elif msg_type == 'gps':
        payload = text.encode('utf-8')
        type_int = MSG_TYPE_GPS
    else:
        payload = text.encode('utf-8')
        type_int = MSG_TYPE_TEXT

    if len(payload) > MAX_PAYLOAD_SIZE:
        print(f"✗ Error: Message too long ({len(payload)} bytes, max {MAX_PAYLOAD_SIZE}).")
        print(f"  This system is designed for short messages only (~SMS length).")
        sys.exit(1)

    framed = frame(payload, msg_type=type_int)
    fec_bytes = fec_encode(framed)
    return fec_bytes, type_int


def _decode_payload(fec_bytes: bytes) -> tuple:
    """
    Decode FEC-protected framed bytes back to message.

    Returns:
        (message_str, msg_type_str, ok) tuple.
    """
    decoded_data = fec_decode(fec_bytes)
    if decoded_data is None:
        return ("", "", False)

    payload, msg_type_int, ok = unframe(decoded_data)
    if not ok:
        return ("", "", False)

    if msg_type_int == MSG_TYPE_EMERGENCY:
        # Reverse-lookup emergency codes
        for name, code in EMERGENCY_CODES.items():
            if payload == code:
                return (name.replace('_', ' '), 'emergency', True)
        return (payload.decode('utf-8', errors='replace'), 'emergency', True)
    elif msg_type_int == MSG_TYPE_GPS:
        return (payload.decode('utf-8', errors='replace'), 'gps', True)
    else:
        return (payload.decode('utf-8', errors='replace'), 'text', True)


def cmd_send(args):
    """Send a message via acoustic FSK modulation."""
    print("+===========================================+")
    print("|  Acoustic Relay -- SEND MODE              |")
    print("+===========================================+")
    print()

    message = args.message
    msg_type = args.type

    print(f"  Message:  \"{message}\"")
    print(f"  Type:     {msg_type}")
    print(f"  Encoding: frame -> FEC -> FSK modulate")
    print()

    # Encode
    fec_bytes, _ = _encode_payload(message, msg_type)
    bits = bytes_to_bits(fec_bytes)

    print(f"  Payload:  {len(message.encode('utf-8'))} bytes")
    print(f"  + FEC:    {len(fec_bytes)} bytes")
    print(f"  Bits:     {len(bits)}")

    # Modulate
    waveform = modulate(bits)

    # Add calibration tone
    if not args.no_calibration:
        waveform = prepend_calibration(waveform, DEFAULT_SAMPLE_RATE)

    duration = len(waveform) / DEFAULT_SAMPLE_RATE
    print(f"  Duration: {duration:.1f} seconds")
    print()

    if args.save:
        _save_wav(waveform, DEFAULT_SAMPLE_RATE, args.save)
        print(f"  [OK] Saved to {args.save} (not played)")
        return

    # Play
    try:
        from audio.audio_io import play
        print(f"  > Playing audio... (hold speaker near receiver's mic)")
        play(waveform, samplerate=DEFAULT_SAMPLE_RATE, blocking=True)
        print(f"  [OK] Transmission complete.")
    except RuntimeError as e:
        print(f"  [FAIL] Audio playback unavailable: {e}")
        print(f"  Saving to 'output.wav' instead...")
        _save_wav(waveform, DEFAULT_SAMPLE_RATE, 'output.wav')
        print(f"  [OK] Saved to output.wav")


def cmd_listen(args):
    """Listen for incoming FSK-modulated data."""
    print("+===========================================+")
    print("|  Acoustic Relay -- LISTEN MODE            |")
    print("+===========================================+")
    print()

    duration = args.duration
    print(f"  Listening for {duration} seconds...")
    print(f"  Hold sender's speaker near this device's mic.")
    print()

    try:
        from audio.audio_io import record
        print(f"  [REC] Recording...")
        samples = record(duration, samplerate=DEFAULT_SAMPLE_RATE)
        print(f"  [DONE] Recording complete. ({len(samples)} samples)")
        print()
    except RuntimeError as e:
        print(f"  [FAIL] Audio recording unavailable: {e}")
        sys.exit(1)

    # Strip calibration and normalize
    if not args.no_calibration:
        print(f"  Calibrating gain...")
        samples = strip_calibration_and_normalize(samples, DEFAULT_SAMPLE_RATE)

    # Demodulate
    print(f"  Demodulating...")
    recovered_bits = demodulate(samples)

    if recovered_bits is None:
        print(f"  [FAIL] Sync pattern not found. No valid signal detected.")
        print(f"  Try: move devices closer, increase volume, reduce background noise.")
        sys.exit(1)

    print(f"  Recovered {len(recovered_bits)} bits")

    # Convert bits to bytes
    recovered_bytes = bits_to_bytes(recovered_bits)

    # FEC decode
    print(f"  FEC decoding...")
    message, msg_type, ok = _decode_payload(recovered_bytes)

    if not ok:
        print(f"  [FAIL] Checksum failed -- data corrupted beyond FEC recovery.")
        print(f"  Try again with less background noise or closer proximity.")
        sys.exit(1)

    print()
    print(f"  +=========================================+")
    print(f"  |  [OK] MESSAGE DECODED SUCCESSFULLY      |")
    print(f"  +-----------------------------------------+")
    print(f"  |  Type: {msg_type:<33}|")
    print(f"  |  Data: {message:<33}|")
    print(f"  +=========================================+")


def cmd_test(args):
    """
    Offline loopback test — no mic/speaker needed.
    Useful for verifying the pipeline works on this machine.
    """
    print("+===========================================+")
    print("|  Acoustic Relay -- LOOPBACK TEST          |")
    print("+===========================================+")
    print()

    message = args.message
    msg_type = args.type

    print(f"  Input:    \"{message}\"")
    print(f"  Type:     {msg_type}")

    # Sender pipeline
    fec_bytes, _ = _encode_payload(message, msg_type)
    bits = bytes_to_bits(fec_bytes)
    waveform = modulate(bits)

    print(f"  Encoded:  {len(fec_bytes)} bytes -> {len(bits)} bits -> {len(waveform)} samples")

    # Optional: simulate channel impairment
    if args.snr is not None:
        from core.channel_sim import simulate_channel
        print(f"  Channel:  simulated (SNR={args.snr} dB)")
        waveform = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=args.snr, seed=42)
    else:
        print(f"  Channel:  clean (no impairment)")

    # Receiver pipeline
    recovered_bits = demodulate(waveform)
    if recovered_bits is None:
        print(f"  [FAIL] sync not found")
        sys.exit(1)

    recovered_bytes = bits_to_bytes(recovered_bits[:len(bits)])
    decoded_message, decoded_type, ok = _decode_payload(recovered_bytes)

    if not ok:
        print(f"  [FAIL] decode/checksum error")
        sys.exit(1)

    match = decoded_message == message or (msg_type == 'emergency' and decoded_message == message.lower().replace(' ', ' '))
    status = "[PASS]" if match else "[FAIL]"
    print(f"  Output:   \"{decoded_message}\"")
    print(f"  Result:   {status}")

    if not match:
        print(f"  Expected: \"{message}\"")
        print(f"  Got:      \"{decoded_message}\"")
        sys.exit(1)


def _save_wav(samples: np.ndarray, sample_rate: int, filepath: str):
    """Save samples to WAV file using channel_sim's helper."""
    from core.channel_sim import _write_wav
    _write_wav(filepath, samples, sample_rate)


def main():
    parser = argparse.ArgumentParser(
        prog='acoustic-relay',
        description='Acoustic Voice-Call Data Relay — send data over sound',
    )
    subparsers = parser.add_subparsers(dest='command', help='Command to run')

    # Send command
    send_parser = subparsers.add_parser('send', help='Send a message via acoustic FSK')
    send_parser.add_argument('message', type=str, help='Message to send')
    send_parser.add_argument('--type', choices=['text', 'gps', 'emergency'],
                            default='text', help='Message type (default: text)')
    send_parser.add_argument('--no-calibration', action='store_true',
                            help='Skip calibration tone')
    send_parser.add_argument('--save', type=str, default=None, metavar='PATH',
                            help='Write WAV to PATH instead of playing (play it separately, e.g. with a media player)')

    # Listen command
    listen_parser = subparsers.add_parser('listen', help='Listen for incoming FSK data')
    listen_parser.add_argument('--duration', type=float, default=15.0,
                              help='Recording duration in seconds (default: 15)')
    listen_parser.add_argument('--no-calibration', action='store_true',
                              help='Skip calibration processing')

    # Test command (offline loopback)
    test_parser = subparsers.add_parser('test', help='Offline loopback test (no audio hardware)')
    test_parser.add_argument('message', type=str, help='Message to test')
    test_parser.add_argument('--type', choices=['text', 'gps', 'emergency'],
                            default='text', help='Message type')
    test_parser.add_argument('--snr', type=float, default=None,
                            help='Simulate channel with this SNR (dB). Omit for clean channel.')

    args = parser.parse_args()

    if args.command == 'send':
        cmd_send(args)
    elif args.command == 'listen':
        cmd_listen(args)
    elif args.command == 'test':
        cmd_test(args)
    else:
        parser.print_help()


def send_main():
    """Entry point for acoustic-send console script."""
    sys.argv = ['acoustic-relay', 'send'] + sys.argv[1:]
    main()


def listen_main():
    """Entry point for acoustic-listen console script."""
    sys.argv = ['acoustic-relay', 'listen'] + sys.argv[1:]
    main()


if __name__ == '__main__':
    main()
