"""
io/audio_io.py — Thin wrapper around sounddevice for mic/speaker I/O.

No DSP logic here — that all lives in core/.
Exposes play(samples, samplerate) and record(duration, samplerate).
"""

import numpy as np

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except (ImportError, OSError):
    SOUNDDEVICE_AVAILABLE = False


def play(samples: np.ndarray, samplerate: int = 44100, blocking: bool = True):
    """
    Play audio samples through the default speaker.

    Args:
        samples: Float32 numpy array of audio samples.
        samplerate: Sample rate in Hz.
        blocking: If True, wait until playback finishes.

    Raises:
        RuntimeError: If sounddevice is not available.
    """
    if not SOUNDDEVICE_AVAILABLE:
        raise RuntimeError(
            "sounddevice not available. Install it with: pip install sounddevice\n"
            "On some systems you may also need PortAudio: "
            "sudo apt-get install libportaudio2 (Linux) or brew install portaudio (macOS)"
        )

    # Ensure float32 and mono
    audio = samples.astype(np.float32)
    if audio.ndim == 1:
        audio = audio.reshape(-1, 1)

    sd.play(audio, samplerate=samplerate)
    if blocking:
        sd.wait()


def record(duration: float, samplerate: int = 44100) -> np.ndarray:
    """
    Record audio from the default microphone.

    Args:
        duration: Recording duration in seconds.
        samplerate: Sample rate in Hz.

    Returns:
        Float32 numpy array of recorded samples (mono).

    Raises:
        RuntimeError: If sounddevice is not available.
    """
    if not SOUNDDEVICE_AVAILABLE:
        raise RuntimeError(
            "sounddevice not available. Install it with: pip install sounddevice"
        )

    num_samples = int(duration * samplerate)
    recording = sd.rec(num_samples, samplerate=samplerate, channels=1, dtype='float32')
    sd.wait()
    return recording.flatten()


def play_and_record(
    samples: np.ndarray,
    samplerate: int = 44100,
    extra_seconds: float = 0.5,
) -> np.ndarray:
    """
    Play audio and simultaneously record from mic (for loopback testing).

    Args:
        samples: Audio to play.
        samplerate: Sample rate.
        extra_seconds: Extra recording time after playback ends.

    Returns:
        Recorded audio.
    """
    if not SOUNDDEVICE_AVAILABLE:
        raise RuntimeError("sounddevice not available")

    duration = len(samples) / samplerate + extra_seconds
    num_samples = int(duration * samplerate)

    audio = samples.astype(np.float32).reshape(-1, 1)

    # Pad play buffer to match record duration
    play_buffer = np.zeros((num_samples, 1), dtype=np.float32)
    play_buffer[:len(audio)] = audio

    recorded = sd.playrec(play_buffer, samplerate=samplerate, channels=1, dtype='float32')
    sd.wait()
    return recorded.flatten()


def list_devices():
    """List available audio devices."""
    if not SOUNDDEVICE_AVAILABLE:
        print("sounddevice not available")
        return
    print(sd.query_devices())
