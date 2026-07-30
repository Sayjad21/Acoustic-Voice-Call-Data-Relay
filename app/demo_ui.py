"""
app/demo_ui.py — Streamlit demo UI: encode, decode-from-upload, and noisy-channel
testing, all from the browser — no mic/speaker, no live audio needed.

Everything round-trips through downloadable/uploadable WAV files:
encode a message or a small file -> download the WAV -> (optionally corrupt
it with a simulated bad channel) -> upload it back -> auto-detect whether
it's text/GPS/emergency or a chunked file, and decode it.

Run with:
    streamlit run app/demo_ui.py
"""

import sys
import os
import io
import wave as wave_module
import time
from typing import Optional, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import streamlit as st
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from core.framing import frame, unframe, MSG_TYPE_TEXT, MSG_TYPE_GPS, MSG_TYPE_EMERGENCY, MAX_PAYLOAD_SIZE
from core.fec import fec_encode, fec_decode
from core.modem import modulate, demodulate, bytes_to_bits, bits_to_bytes, DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE
from core.channel_sim import simulate_channel
from core.file_transfer import (
    chunks_needed, estimate_seconds, encode_file_to_waveform, detect_and_decode,
    CHUNK_DATA_SIZE, CHUNK_BLOCK_BITS, GAP_SECONDS,
)
from core.image_codec import (
    looks_like_image, is_downsampled_format, encode_downsampled, decode_downsampled,
)
from audio.calibration import prepend_calibration, strip_calibration_and_normalize

# Emergency presets
EMERGENCY_PRESETS = {
    "🟢 Safe": ("safe", MSG_TYPE_EMERGENCY, b'\x01'),
    "🔴 Need Help": ("need help", MSG_TYPE_EMERGENCY, b'\x02'),
    "🏥 Medical Emergency": ("medical emergency", MSG_TYPE_EMERGENCY, b'\x03'),
}

_IMAGE_MAGIC = [
    (b'\x89PNG\r\n\x1a\n', 'png'),
    (b'\xff\xd8\xff', 'jpg'),
    (b'BM', 'bmp'),
    (b'GIF87a', 'gif'),
    (b'GIF89a', 'gif'),
]


def _sniff_image_ext(data: bytes) -> Optional[str]:
    """Guess a file extension from magic bytes, for images specifically."""
    for magic, ext in _IMAGE_MAGIC:
        if data.startswith(magic):
            return ext
    return None


def _wav_bytes(waveform: np.ndarray, sample_rate: int) -> bytes:
    """Encode a float32 waveform as 16-bit PCM WAV bytes, in memory."""
    peak = np.max(np.abs(waveform))
    normalized = waveform / peak * 32767 if peak > 0 else waveform
    int_samples = normalized.astype(np.int16)

    buf = io.BytesIO()
    with wave_module.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(int_samples.tobytes())
    return buf.getvalue()


def _read_wav_bytes(file_obj) -> Tuple[np.ndarray, int]:
    """Read a WAV file-like object into a float32 mono sample array."""
    file_obj.seek(0)
    with wave_module.open(file_obj, 'rb') as wf:
        n_channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    if sample_width == 2:
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 4:
        samples = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        samples = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 127.5 - 1.0

    if n_channels > 1:
        samples = samples.reshape(-1, n_channels)[:, 0]

    return samples, sample_rate


def create_waveform_plot(samples: np.ndarray, sample_rate: int, title: str = "Waveform") -> Figure:
    """Create a waveform plot."""
    fig, ax = plt.subplots(figsize=(10, 3))
    fig.patch.set_facecolor('#0E1117')
    ax.set_facecolor('#0E1117')

    t = np.arange(len(samples)) / sample_rate
    ax.plot(t, samples, color='#00D4FF', linewidth=0.5, alpha=0.8)
    ax.set_xlabel('Time (s)', color='#FAFAFA')
    ax.set_ylabel('Amplitude', color='#FAFAFA')
    ax.set_title(title, color='#FAFAFA', fontweight='bold')
    ax.tick_params(colors='#888888')
    ax.set_ylim(-1.1, 1.1)
    for spine in ax.spines.values():
        spine.set_color('#333333')
    fig.tight_layout()
    return fig


def create_spectrogram_plot(samples: np.ndarray, sample_rate: int, title: str = "Spectrogram") -> Figure:
    """Create a spectrogram plot showing FSK tones."""
    fig, ax = plt.subplots(figsize=(10, 4))
    fig.patch.set_facecolor('#0E1117')
    ax.set_facecolor('#0E1117')

    ax.specgram(samples, NFFT=1024, Fs=sample_rate, noverlap=512,
                cmap='inferno', vmin=-80, vmax=-10)
    ax.set_xlabel('Time (s)', color='#FAFAFA')
    ax.set_ylabel('Frequency (Hz)', color='#FAFAFA')
    ax.set_title(title, color='#FAFAFA', fontweight='bold')
    ax.set_ylim(0, 4000)
    ax.tick_params(colors='#888888')

    ax.axhline(y=600, color='#00FF88', linestyle='--', alpha=0.5, label='Mark (600 Hz)')
    ax.axhline(y=1200, color='#FF6B6B', linestyle='--', alpha=0.5, label='Space (1200 Hz)')
    ax.legend(loc='upper right', fontsize=8, facecolor='#1E1E1E', edgecolor='#333333',
              labelcolor='#FAFAFA')

    for spine in ax.spines.values():
        spine.set_color('#333333')
    fig.tight_layout()
    return fig


def main():
    st.set_page_config(
        page_title="Acoustic Relay — Data Over Voice",
        page_icon="📡",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    :root {
        --color-bg: #0E1117;
        --color-bg-elevated: #161B27;
        --color-surface: #1a1a2e;
        --color-border: #333355;
        --color-border-soft: #333366;

        --color-accent-cyan: #00D4FF;
        --color-accent-purple: #7B68EE;
        --color-accent-pink: #FF6B9D;

        --color-success: #00FF88;
        --color-success-bg-from: #0a2a1a;
        --color-success-bg-to: #1a3828;
        --color-success-border: #2a5a3a;

        --color-error: #FF6B6B;
        --color-error-bg-from: #2a0a0a;
        --color-error-bg-to: #381a1a;
        --color-error-border: #5a2a2a;

        --color-warning: #FFD93D;

        --color-text: #FAFAFA;
        --color-text-muted: #8888AA;
        --color-text-dim: #888888;

        --space-1: 4px;
        --space-2: 8px;
        --space-3: 12px;
        --space-4: 16px;
        --space-6: 24px;
        --space-8: 32px;

        --radius-sm: 6px;
        --radius-md: 10px;
        --radius-lg: 16px;

        --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.3);
        --shadow-md: 0 4px 12px rgba(0, 0, 0, 0.35);
        --shadow-lg: 0 8px 24px rgba(0, 0, 0, 0.4);
        --shadow-focus: 0 0 0 3px rgba(0, 212, 255, 0.25);

        --transition-fast: 150ms ease-out;
        --transition-base: 250ms ease-out;
    }

    .stApp {
        font-family: 'Inter', sans-serif;
    }

    /* ---- Focus ring: never removed, always restyled ---- */
    a:focus-visible, button:focus-visible, [role="button"]:focus-visible,
    input:focus-visible, textarea:focus-visible, [tabindex]:focus-visible {
        outline: 2px solid var(--color-accent-cyan) !important;
        outline-offset: 2px !important;
    }

    /* ---- Section headings: consistent rhythm ---- */
    h2 {
        margin-top: var(--space-8) !important;
        padding-bottom: var(--space-2);
        border-bottom: 1px solid var(--color-border);
    }

    .main-header {
        background: linear-gradient(135deg, #0a0a1a 0%, #1a1a3e 50%, #0a0a1a 100%);
        border: 1px solid var(--color-border-soft);
        border-radius: var(--radius-lg);
        padding: var(--space-8) var(--space-6);
        margin-bottom: var(--space-6);
        text-align: center;
    }

    .main-header h1 {
        background: linear-gradient(90deg, var(--color-accent-cyan), var(--color-accent-purple), var(--color-accent-pink));
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 2.5rem;
        font-weight: 700;
        margin: 0;
    }

    .main-header p {
        color: var(--color-text-muted);
        font-size: 1.1rem;
        margin-top: var(--space-2);
    }

    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: var(--space-2);
        justify-content: center;
        margin-top: var(--space-4);
    }

    .badge {
        background: rgba(0, 212, 255, 0.08);
        border: 1px solid var(--color-border-soft);
        color: var(--color-text-muted);
        border-radius: 999px;
        padding: var(--space-1) var(--space-3);
        font-size: 0.8rem;
        font-weight: 500;
    }

    .status-box, .success-box, .error-box {
        border-radius: var(--radius-md);
        padding: var(--space-6);
        margin: var(--space-4) 0;
        box-shadow: var(--shadow-sm);
        transition: transform var(--transition-fast), box-shadow var(--transition-fast);
    }

    .status-box:hover, .success-box:hover, .error-box:hover {
        transform: translateY(-2px);
        box-shadow: var(--shadow-md);
    }

    .status-box {
        background: linear-gradient(135deg, #0d1b2a 0%, #1b2838 100%);
        border: 1px solid #334455;
    }

    .success-box {
        background: linear-gradient(135deg, var(--color-success-bg-from) 0%, var(--color-success-bg-to) 100%);
        border: 1px solid var(--color-success-border);
    }

    .error-box {
        background: linear-gradient(135deg, var(--color-error-bg-from) 0%, var(--color-error-bg-to) 100%);
        border: 1px solid var(--color-error-border);
    }

    .metric-card {
        background: var(--color-surface);
        border: 1px solid var(--color-border);
        border-radius: var(--radius-md);
        padding: var(--space-4);
        text-align: center;
        transition: border-color var(--transition-fast);
    }

    .metric-card:hover {
        border-color: var(--color-accent-cyan);
    }

    /* ---- Native widgets: brought into the same design system ---- */
    .stButton > button {
        border-radius: var(--radius-sm) !important;
        font-weight: 600 !important;
        transition: transform var(--transition-fast), box-shadow var(--transition-fast), filter var(--transition-fast) !important;
    }

    .stButton > button[kind="primary"] {
        background: linear-gradient(90deg, var(--color-accent-cyan), var(--color-accent-purple)) !important;
        border: none !important;
        color: #06111a !important;
    }

    .stButton > button:hover:not(:disabled) {
        transform: translateY(-1px);
        filter: brightness(1.08);
        box-shadow: var(--shadow-md);
    }

    .stButton > button:active:not(:disabled) {
        transform: translateY(0);
        filter: brightness(0.95);
    }

    .stButton > button:disabled {
        opacity: 0.45 !important;
        cursor: not-allowed !important;
        filter: none !important;
    }

    [data-testid="stFileUploaderDropzone"] {
        border: 1.5px dashed var(--color-border-soft) !important;
        border-radius: var(--radius-md) !important;
        transition: border-color var(--transition-fast), background-color var(--transition-fast) !important;
    }

    [data-testid="stFileUploaderDropzone"]:hover {
        border-color: var(--color-accent-cyan) !important;
        background-color: rgba(0, 212, 255, 0.04) !important;
    }

    [data-testid="stMetric"] {
        background: var(--color-surface);
        border: 1px solid var(--color-border);
        border-radius: var(--radius-md);
        padding: var(--space-3) var(--space-4);
        transition: border-color var(--transition-fast);
    }

    [data-testid="stMetric"]:hover {
        border-color: var(--color-accent-cyan);
    }

    [data-testid="stAlert"] {
        border-radius: var(--radius-md) !important;
        box-shadow: var(--shadow-sm);
    }

    .stTabs [data-baseweb="tab"] {
        transition: color var(--transition-fast) !important;
    }

    .stTabs [aria-selected="true"] {
        color: var(--color-accent-cyan) !important;
    }

    .stTabs [data-baseweb="tab-highlight"] {
        background-color: var(--color-accent-cyan) !important;
    }
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div class="main-header">
        <h1>📡 Acoustic Relay</h1>
        <p>Data transmission over voice calls — no internet, no SMS, just sound</p>
        <div class="badge-row">
            <span class="badge">📵 No internet needed</span>
            <span class="badge">✉️ No SMS needed</span>
            <span class="badge">🔊 Just sound</span>
            <span class="badge">🎯 Byte-for-byte</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("### ⚙️ Settings")

        mode = st.radio("Mode", [
            "📤 Encode Message",
            "🖼️ Encode File / Image",
            "📥 Decode Uploaded Audio",
            "🌩️ Noisy Channel Test",
            "📊 BER Sweep",
        ])

        st.markdown("---")
        st.markdown("### 🎛️ Parameters")
        baud_rate = st.slider("Baud Rate", 10, 200, DEFAULT_BAUD_RATE, step=10)
        fec_nsym = st.slider("FEC Symbols", 8, 64, 32, step=4)

        st.markdown("---")
        st.markdown("### 📋 About")
        st.markdown("""
        **Acoustic Relay** encodes data as sound (FSK
        modulation), transmittable over a standard
        GSM 2G voice call.

        Works when internet & SMS are blocked —
        only needs a voice line.

        This demo is upload/download based: generate
        a WAV here, or upload one to decode — no mic
        or speaker needed to try it out.

        🏆 *July Hackathon 2026 — Crisis Tech*
        """)

    if mode == "📤 Encode Message":
        _render_encode_message(baud_rate, fec_nsym)
    elif mode == "🖼️ Encode File / Image":
        _render_encode_file(baud_rate)
    elif mode == "📥 Decode Uploaded Audio":
        _render_decode_upload(baud_rate)
    elif mode == "🌩️ Noisy Channel Test":
        _render_noisy_test(baud_rate)
    else:
        _render_channel_analysis(baud_rate)


def _render_encode_message(baud_rate, fec_nsym):
    """Encode text/GPS/emergency messages, with a downloadable WAV."""
    st.markdown("## 📤 Compose & Encode Message")

    col1, col2 = st.columns([2, 1])

    with col1:
        msg_type = st.selectbox("Message Type", ["💬 Free Text", "📍 GPS Coordinates", "🚨 Emergency Code"])

        if msg_type == "🚨 Emergency Code":
            preset = st.selectbox("Select Status", list(EMERGENCY_PRESETS.keys()))
            message = EMERGENCY_PRESETS[preset][0]
            type_int = MSG_TYPE_EMERGENCY
            payload = EMERGENCY_PRESETS[preset][2]
        elif msg_type == "📍 GPS Coordinates":
            lat = st.number_input("Latitude", value=23.8103, format="%.4f")
            lon = st.number_input("Longitude", value=90.4125, format="%.4f")
            message = f"{lat},{lon}"
            type_int = MSG_TYPE_GPS
            payload = message.encode('utf-8')
        else:
            message = st.text_area("Message", value="safe, at shelter B",
                                   max_chars=MAX_PAYLOAD_SIZE,
                                   help=f"Max {MAX_PAYLOAD_SIZE} characters")
            type_int = MSG_TYPE_TEXT
            payload = message.encode('utf-8')

    with col2:
        st.markdown("### 📊 Stats")
        st.metric("Payload Size", f"{len(payload)} bytes")
        estimated_bits = len(fec_encode(frame(payload, msg_type=type_int), nsym=fec_nsym)) * 8
        estimated_duration = estimated_bits / baud_rate
        st.metric("Estimated Duration", f"{estimated_duration:.1f}s")
        st.metric("Baud Rate", f"{baud_rate} bps")

    add_calibration = st.checkbox("Add calibration tone", value=True,
                                   help="900 Hz reference tone for receiver auto-gain — keep this on unless decoding with --no-calibration")

    if st.button("🔊 Generate & Encode", type="primary", use_container_width=True):
        with st.spinner("Encoding..."):
            framed = frame(payload, msg_type=type_int)
            fec_bytes = fec_encode(framed, nsym=fec_nsym)
            bits = bytes_to_bits(fec_bytes)
            waveform = modulate(bits, baud_rate=baud_rate)
            if add_calibration:
                waveform = prepend_calibration(waveform, DEFAULT_SAMPLE_RATE)
            duration = len(waveform) / DEFAULT_SAMPLE_RATE

        st.markdown(f"""
        <div class="success-box">
            <h3 style="color: #00FF88; margin-top: 0;">✅ Encoded Successfully</h3>
            <p style="color: #AACCAA;">
                Message: "<strong>{message}</strong>"<br>
                Payload: {len(payload)} bytes → {len(fec_bytes)} bytes (with FEC) → {len(bits)} bits<br>
                Audio duration: {duration:.1f} seconds
            </p>
        </div>
        """, unsafe_allow_html=True)

        wav_data = _wav_bytes(waveform, DEFAULT_SAMPLE_RATE)
        st.audio(wav_data, format='audio/wav')
        st.download_button("⬇️ Download WAV", data=wav_data, file_name="message_signal.wav",
                           mime="audio/wav", use_container_width=True)

        tab1, tab2 = st.tabs(["📈 Waveform", "🌈 Spectrogram"])
        with tab1:
            fig = create_waveform_plot(waveform, DEFAULT_SAMPLE_RATE, "Modulated FSK Signal")
            st.pyplot(fig)
            plt.close(fig)
        with tab2:
            fig = create_spectrogram_plot(waveform, DEFAULT_SAMPLE_RATE, "FSK Spectrogram — Tone Frequencies")
            st.pyplot(fig)
            plt.close(fig)

        st.session_state['last_waveform'] = waveform
        st.session_state['last_sample_rate'] = DEFAULT_SAMPLE_RATE
        st.session_state['last_label'] = f'"{message}"'

        st.info("💡 Head to **Decode Uploaded Audio** and upload this WAV (or use "
                "**Noisy Channel Test** to corrupt it first) to complete the round trip.")


def _render_encode_file(baud_rate):
    """Encode an arbitrary uploaded file (image or otherwise) into a chunked WAV."""
    st.markdown("## 🖼️ Encode a File (Image or Any Small File)")
    st.markdown(
        "Splits the file into 160-byte chunks and sends each one through the "
        "same frame → FEC → FSK pipeline as a text message. Fixed overhead "
        "means each chunk costs time regardless of how much of it is used — "
        "this is for tiny files (small icons/logos), not photos."
    )

    uploaded = st.file_uploader("Choose a file to send", type=None)

    if uploaded is not None:
        original_data = uploaded.getvalue()
        is_image = looks_like_image(original_data)
        total_chunks = chunks_needed(len(original_data))
        est_seconds = estimate_seconds(total_chunks, baud_rate)

        col1, col2, col3 = st.columns(3)
        col1.metric("File Size", f"{len(original_data)} bytes")
        col2.metric("Chunks", f"{total_chunks} ({CHUNK_DATA_SIZE} B/chunk)")
        col3.metric("Est. Audio Duration", f"{est_seconds:.0f}s ({est_seconds/60:.1f} min)")

        auto_downsample = False
        target_seconds = 120
        if is_image and est_seconds > 60:
            auto_downsample = st.checkbox(
                "🪄 Auto-downsample this image to fit a time budget (lossy — sends a small thumbnail)",
                value=True,
            )
            if auto_downsample:
                target_seconds = st.slider("Target audio duration (seconds)", 20, 180, 120, step=10)

        add_calibration = st.checkbox("Add calibration tone", value=True, key="file_cal")

        data = original_data
        if auto_downsample:
            per_chunk_time = CHUNK_BLOCK_BITS / baud_rate + GAP_SECONDS
            budget_chunks = max(1, int(target_seconds / per_chunk_time))
            max_bytes = budget_chunks * CHUNK_DATA_SIZE
            blob = encode_downsampled(original_data, max_bytes)
            if blob is not None:
                data = blob
                total_chunks = chunks_needed(len(data))
                est_seconds = estimate_seconds(total_chunks, baud_rate)
                st.success(f"Downsampled {len(original_data)} bytes → {len(data)} bytes "
                           f"(~{est_seconds:.0f}s instead of the full-size estimate above)")
            else:
                st.error("Could not downsample this file (not a loadable image, or budget too small). Sending raw.")

        proceed = True
        if est_seconds > 180:
            st.warning(
                f"⚠️ Estimated {est_seconds/60:.1f} minutes — this is meant for tiny files. "
                f"Raise the sidebar baud rate to speed it up, or confirm below to proceed anyway."
            )
            proceed = st.checkbox("I understand this will take a while — proceed anyway")

        if st.button("🔊 Generate & Encode", type="primary", use_container_width=True, disabled=not proceed):
            progress_bar = st.progress(0, text="Starting...")

            def progress_cb(i, total, status):
                progress_bar.progress(i / total, text=f"Chunk {i}/{total} ({status})")

            with st.spinner("Encoding..."):
                waveform = encode_file_to_waveform(data, baud_rate=baud_rate, progress_cb=progress_cb)
                if add_calibration:
                    waveform = prepend_calibration(waveform, DEFAULT_SAMPLE_RATE)
                duration = len(waveform) / DEFAULT_SAMPLE_RATE

            progress_bar.progress(1.0, text="Done")

            st.markdown(f"""
            <div class="success-box">
                <h3 style="color: #00FF88; margin-top: 0;">✅ Encoded Successfully</h3>
                <p style="color: #AACCAA;">
                    File: <strong>{uploaded.name}</strong> ({len(data)} bytes, {total_chunks} chunks)<br>
                    Audio duration: {duration:.1f} seconds
                </p>
            </div>
            """, unsafe_allow_html=True)

            wav_data = _wav_bytes(waveform, DEFAULT_SAMPLE_RATE)
            st.audio(wav_data, format='audio/wav')
            st.download_button("⬇️ Download WAV", data=wav_data, file_name="file_signal.wav",
                               mime="audio/wav", use_container_width=True)

            fig = create_spectrogram_plot(waveform, DEFAULT_SAMPLE_RATE, "FSK Spectrogram — File Transfer")
            st.pyplot(fig)
            plt.close(fig)

            st.session_state['last_waveform'] = waveform
            st.session_state['last_sample_rate'] = DEFAULT_SAMPLE_RATE
            st.session_state['last_label'] = f"file: {uploaded.name}"

            st.info("💡 Head to **Decode Uploaded Audio** and upload this WAV to reconstruct "
                    "the file — the decoder auto-detects it's a chunked file, not text.")


def _render_decode_upload(baud_rate):
    """Upload a WAV and auto-detect + decode: text/GPS/emergency or a chunked file."""
    st.markdown("## 📥 Decode Uploaded Audio")
    st.markdown(
        "Upload any WAV produced by this app (or the CLI). The decoder "
        "auto-detects whether it's a short message or a chunked file, and "
        "reconstructs it — including rendering an image directly if that's "
        "what was sent."
    )

    uploaded = st.file_uploader("Upload a WAV file to decode", type=['wav'], key="decode_upload")
    use_calibration = st.checkbox("Recording includes calibration tone", value=True, key="decode_cal")

    use_last = False
    if 'last_waveform' in st.session_state:
        use_last = st.checkbox(
            f"Use last generated signal instead ({st.session_state.get('last_label', '')})",
            value=False,
        )

    if st.button("🔍 Decode", type="primary", use_container_width=True, disabled=(uploaded is None and not use_last)):
        if use_last:
            samples = st.session_state['last_waveform']
            sample_rate = st.session_state['last_sample_rate']
        else:
            samples, sample_rate = _read_wav_bytes(uploaded)

        if use_calibration:
            samples = strip_calibration_and_normalize(samples, sample_rate)

        if sample_rate != DEFAULT_SAMPLE_RATE:
            from scipy.signal import resample
            target_len = int(len(samples) * DEFAULT_SAMPLE_RATE / sample_rate)
            samples = resample(samples, target_len).astype(np.float32)
            sample_rate = DEFAULT_SAMPLE_RATE

        progress_bar = st.progress(0, text="Analyzing...")

        def progress_cb(i, total, status):
            progress_bar.progress(min(i / max(total, 1), 1.0), text=f"Chunk {i}/{total} ({status})")

        with st.spinner("Decoding..."):
            result = detect_and_decode(samples, sample_rate, baud_rate, progress_cb=progress_cb)

        progress_bar.empty()
        _render_decode_result(result)


def _render_decode_result(result: dict):
    kind = result.get('kind')

    if kind == 'fail':
        st.markdown(f"""
        <div class="error-box">
            <h3 style="color: #FF6B6B; margin-top: 0;">❌ Decode Failed</h3>
            <p style="color: #CC8888;">{result.get('reason', 'No valid signal detected.')}</p>
        </div>
        """, unsafe_allow_html=True)
        if 'chunk_status' in result:
            st.table(result['chunk_status'])
        return

    if kind == 'file':
        data = result['data']

        st.markdown(f"""
        <div class="success-box">
            <h3 style="color: #00FF88; margin-top: 0;">✅ File Decoded Successfully!</h3>
            <p style="color: #AACCAA;">{len(data)} bytes reassembled from {len(result['chunk_status'])} chunk(s).</p>
        </div>
        """, unsafe_allow_html=True)

        if is_downsampled_format(data):
            png_bytes, thumb_w, thumb_h = decode_downsampled(data)
            st.info(f"🪄 Detected an auto-downsampled thumbnail ({thumb_w}x{thumb_h}) — "
                    f"auto-upsampled to a viewable image below. This is a lossy "
                    f"nearest-neighbor enlargement, not the original resolution.")
            st.image(png_bytes, caption=f"Auto-upsampled from {thumb_w}x{thumb_h} thumbnail")
            st.download_button("⬇️ Download Upsampled PNG", data=png_bytes,
                               file_name="received_upsampled.png", mime="image/png")
        else:
            ext = _sniff_image_ext(data)
            if ext in ('png', 'jpg', 'bmp', 'gif'):
                st.image(data, caption=f"Reconstructed image ({ext}, {len(data)} bytes)")
            else:
                st.write("File type not recognized as a common image format — offering raw download.")

            st.download_button(
                "⬇️ Download Reconstructed File",
                data=data,
                file_name=f"received.{ext or 'bin'}",
                mime=f"image/{ext}" if ext else "application/octet-stream",
            )

        with st.expander("Chunk-by-chunk status"):
            st.table(result['chunk_status'])
        return

    # text / gps / emergency
    payload = result['payload']
    msg_type = result.get('msg_type')
    text = payload.decode('utf-8', errors='replace')

    icon = {'text': '💬', 'gps': '📍', 'emergency': '🚨'}.get(kind, '📄')
    label = {'text': 'Text Message', 'gps': 'GPS Coordinates', 'emergency': 'Emergency Code'}.get(kind, f'Type 0x{msg_type:02x}')

    st.markdown(f"""
    <div class="success-box">
        <h3 style="color: #00FF88; margin-top: 0;">✅ {icon} {label} Decoded!</h3>
        <p style="color: #AACCAA; font-size: 1.5rem;">
            "<strong>{text}</strong>"
        </p>
    </div>
    """, unsafe_allow_html=True)


def _render_noisy_test(baud_rate):
    """Corrupt a signal with a simulated bad channel, then auto-decode it — live."""
    st.markdown("## 🌩️ Noisy Channel Test")
    st.markdown(
        "Runs a signal through the same simulated GSM channel as `app.cli test --snr` "
        "(bandpass filter → narrowband resample → AWGN), then decodes the result — "
        "shows exactly how much abuse the FEC can absorb before it breaks."
    )

    source = st.radio("Signal source", ["Use last generated signal", "Upload a WAV"], horizontal=True)

    samples = None
    sample_rate = None

    if source == "Use last generated signal":
        if 'last_waveform' in st.session_state:
            samples = st.session_state['last_waveform']
            sample_rate = st.session_state['last_sample_rate']
            st.caption(f"Using: {st.session_state.get('last_label', 'last signal')}")
        else:
            st.info("No signal generated yet this session — encode a message or file first, "
                    "or switch to 'Upload a WAV'.")
    else:
        uploaded = st.file_uploader("Upload a clean WAV", type=['wav'], key="noisy_upload")
        if uploaded is not None:
            samples, sample_rate = _read_wav_bytes(uploaded)

    if samples is None:
        return

    col1, col2 = st.columns(2)
    snr_db = col1.slider("Channel SNR (dB)", -25, 40, 15,
                          help="Lower = worse channel. Text/small files survive surprisingly far into negative dB.")
    seed = col2.number_input("Noise seed", value=42, step=1)
    use_calibration = st.checkbox("Signal includes calibration tone", value=True, key="noisy_cal")

    if st.button("⚡ Corrupt & Decode", type="primary", use_container_width=True):
        with st.spinner("Simulating channel..."):
            impaired = simulate_channel(samples, sample_rate, snr_db=snr_db, seed=int(seed))

        col1, col2 = st.columns(2)
        with col1:
            fig = create_waveform_plot(samples[:sample_rate * 2], sample_rate, "Clean (first 2s)")
            st.pyplot(fig)
            plt.close(fig)
        with col2:
            fig = create_waveform_plot(impaired[:sample_rate * 2], sample_rate, f"After Channel (SNR={snr_db}dB)")
            st.pyplot(fig)
            plt.close(fig)

        decode_samples = impaired
        if use_calibration:
            decode_samples = strip_calibration_and_normalize(decode_samples, sample_rate)

        with st.spinner("Decoding degraded signal..."):
            result = detect_and_decode(decode_samples, sample_rate, baud_rate)

        _render_decode_result(result)

        wav_data = _wav_bytes(impaired, sample_rate)
        st.download_button("⬇️ Download Noisy WAV", data=wav_data, file_name=f"noisy_snr{snr_db}.wav", mime="audio/wav")


def _render_channel_analysis(baud_rate):
    """BER sweep / channel analysis mode."""
    st.markdown("## 📊 Channel Analysis & BER Measurement")
    st.markdown("*Sweep SNR to find the system's operating margin*")

    if st.button("📈 Run BER Sweep", type="primary", use_container_width=True):
        test_message = "test payload data"
        payload = test_message.encode('utf-8')
        framed = frame(payload)
        fec_bytes = fec_encode(framed)
        bits = bytes_to_bits(fec_bytes)

        snr_values = list(range(5, 41, 5))
        ber_results = []
        success_rates = []

        progress = st.progress(0)

        for idx, snr in enumerate(snr_values):
            bers = []
            successes = 0
            trials = 20

            for seed in range(trials):
                waveform = modulate(bits, baud_rate=baud_rate)
                impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=snr, seed=seed)
                recovered = demodulate(impaired, baud_rate=baud_rate)

                if recovered is None:
                    bers.append(1.0)
                else:
                    min_len = min(len(bits), len(recovered))
                    errors = sum(a != b for a, b in zip(bits[:min_len], recovered[:min_len]))
                    ber = errors / min_len if min_len > 0 else 1.0
                    bers.append(ber)

                    rec_bytes = bits_to_bytes(recovered[:len(bits)])
                    decoded = fec_decode(rec_bytes)
                    if decoded is not None:
                        rec_payload, _, ok = unframe(decoded)
                        if ok and rec_payload == payload:
                            successes += 1

            ber_results.append(np.mean(bers))
            success_rates.append(successes / trials * 100)
            progress.progress((idx + 1) / len(snr_values))

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
        fig.patch.set_facecolor('#0E1117')

        ax1.set_facecolor('#0E1117')
        ax1.semilogy(snr_values, [max(b, 1e-6) for b in ber_results],
                     'o-', color='#FF6B9D', linewidth=2, markersize=8)
        ax1.set_xlabel('SNR (dB)', color='#FAFAFA')
        ax1.set_ylabel('Bit Error Rate', color='#FAFAFA')
        ax1.set_title('BER vs SNR', color='#FAFAFA', fontweight='bold')
        ax1.tick_params(colors='#888888')
        ax1.grid(True, alpha=0.2, color='#444444')
        for spine in ax1.spines.values():
            spine.set_color('#333333')

        ax2.set_facecolor('#0E1117')
        colors = ['#FF6B6B' if r < 70 else '#FFD93D' if r < 100 else '#00FF88' for r in success_rates]
        ax2.bar(snr_values, success_rates, color=colors, width=3, alpha=0.8)
        ax2.set_xlabel('SNR (dB)', color='#FAFAFA')
        ax2.set_ylabel('Full Pipeline Success Rate (%)', color='#FAFAFA')
        ax2.set_title('Decode Success Rate vs SNR', color='#FAFAFA', fontweight='bold')
        ax2.set_ylim(0, 110)
        ax2.tick_params(colors='#888888')
        ax2.grid(True, alpha=0.2, color='#444444', axis='y')
        for spine in ax2.spines.values():
            spine.set_color('#333333')

        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

        st.markdown("### 📋 Detailed Results")
        table_data = {
            "SNR (dB)": snr_values,
            "Avg BER": [f"{b:.6f}" for b in ber_results],
            "Success Rate": [f"{r:.0f}%" for r in success_rates],
            "Status": ["✅" if r == 100 else "⚠️" if r >= 70 else "❌" for r in success_rates],
        }
        st.dataframe(table_data, use_container_width=True)


if __name__ == '__main__':
    main()
