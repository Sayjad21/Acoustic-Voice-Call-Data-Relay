"""
app/demo_ui.py — Streamlit demo UI with live waveform/spectrogram visualization.

This is the demo-video centerpiece: a visual "sending... 40%... decoded" progress UI
that makes the acoustic relay tangible to judges and viewers.

Run with:
    streamlit run app/demo_ui.py
"""

import sys
import os
import time

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import streamlit as st
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from core.framing import frame, unframe, MSG_TYPE_TEXT, MSG_TYPE_GPS, MSG_TYPE_EMERGENCY, MAX_PAYLOAD_SIZE
from core.fec import fec_encode, fec_decode
from core.modem import modulate, demodulate, bytes_to_bits, bits_to_bytes, DEFAULT_SAMPLE_RATE, DEFAULT_BAUD_RATE
from core.channel_sim import simulate_channel

# Emergency presets
EMERGENCY_PRESETS = {
    "🟢 Safe": ("safe", MSG_TYPE_EMERGENCY, b'\x01'),
    "🔴 Need Help": ("need help", MSG_TYPE_EMERGENCY, b'\x02'),
    "🏥 Medical Emergency": ("medical emergency", MSG_TYPE_EMERGENCY, b'\x03'),
}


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
    ax.set_ylim(0, 4000)  # Focus on telephone band
    ax.tick_params(colors='#888888')

    # Mark FSK tone frequencies
    ax.axhline(y=600, color='#00FF88', linestyle='--', alpha=0.5, label='Mark (600 Hz)')
    ax.axhline(y=1200, color='#FF6B6B', linestyle='--', alpha=0.5, label='Space (1200 Hz)')
    ax.legend(loc='upper right', fontsize=8, facecolor='#1E1E1E', edgecolor='#333333',
              labelcolor='#FAFAFA')

    for spine in ax.spines.values():
        spine.set_color('#333333')
    fig.tight_layout()
    return fig


def main():
    # Page config
    st.set_page_config(
        page_title="Acoustic Relay — Data Over Voice",
        page_icon="📡",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Custom CSS for dark premium look
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    .stApp {
        font-family: 'Inter', sans-serif;
    }

    .main-header {
        background: linear-gradient(135deg, #0a0a1a 0%, #1a1a3e 50%, #0a0a1a 100%);
        border: 1px solid #333366;
        border-radius: 16px;
        padding: 2rem;
        margin-bottom: 2rem;
        text-align: center;
    }

    .main-header h1 {
        background: linear-gradient(90deg, #00D4FF, #7B68EE, #FF6B9D);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 2.5rem;
        font-weight: 700;
        margin: 0;
    }

    .main-header p {
        color: #8888AA;
        font-size: 1.1rem;
        margin-top: 0.5rem;
    }

    .status-box {
        background: linear-gradient(135deg, #0d1b2a 0%, #1b2838 100%);
        border: 1px solid #334455;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
    }

    .success-box {
        background: linear-gradient(135deg, #0a2a1a 0%, #1a3828 100%);
        border: 1px solid #2a5a3a;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
    }

    .error-box {
        background: linear-gradient(135deg, #2a0a0a 0%, #381a1a 100%);
        border: 1px solid #5a2a2a;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
    }

    .metric-card {
        background: #1a1a2e;
        border: 1px solid #333355;
        border-radius: 10px;
        padding: 1rem;
        text-align: center;
    }
    </style>
    """, unsafe_allow_html=True)

    # Header
    st.markdown("""
    <div class="main-header">
        <h1>📡 Acoustic Relay</h1>
        <p>Data transmission over voice calls — no internet, no SMS, just sound</p>
    </div>
    """, unsafe_allow_html=True)

    # Sidebar
    with st.sidebar:
        st.markdown("### ⚙️ Settings")

        mode = st.radio("Mode", ["📤 Send (Simulate)", "🔬 Full Pipeline Test", "📊 Channel Analysis"])

        st.markdown("---")
        st.markdown("### 🎛️ Parameters")
        baud_rate = st.slider("Baud Rate", 10, 200, DEFAULT_BAUD_RATE, step=10)
        snr_db = st.slider("Channel SNR (dB)", 5, 40, 25)
        fec_nsym = st.slider("FEC Symbols", 8, 64, 32, step=4)

        st.markdown("---")
        st.markdown("### 📋 About")
        st.markdown("""
        **Acoustic Relay** uses FSK modulation to encode
        data as sound, transmittable over a standard
        GSM 2G voice call.

        Works when internet & SMS are blocked —
        only needs a voice line.

        🏆 *July Hackathon 2026 — Crisis Tech*
        """)

    # Main content
    if mode == "📤 Send (Simulate)":
        _render_send_mode(baud_rate, snr_db, fec_nsym)
    elif mode == "🔬 Full Pipeline Test":
        _render_pipeline_test(baud_rate, snr_db, fec_nsym)
    else:
        _render_channel_analysis(baud_rate, snr_db)


def _render_send_mode(baud_rate, snr_db, fec_nsym):
    """Render the send/encode mode."""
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
        estimated_bits = len(fec_encode(frame(payload, msg_type=type_int))) * 8
        estimated_duration = estimated_bits / baud_rate
        st.metric("Estimated Duration", f"{estimated_duration:.1f}s")
        st.metric("Baud Rate", f"{baud_rate} bps")

    if st.button("🔊 Generate & Encode", type="primary", use_container_width=True):
        with st.spinner("Encoding..."):
            progress = st.progress(0, text="Framing payload...")
            time.sleep(0.2)

            # Frame
            framed = frame(payload, msg_type=type_int)
            progress.progress(25, text="Applying FEC protection...")
            time.sleep(0.2)

            # FEC
            fec_bytes = fec_encode(framed, nsym=fec_nsym)
            bits = bytes_to_bits(fec_bytes)
            progress.progress(50, text="FSK modulating...")
            time.sleep(0.2)

            # Modulate
            waveform = modulate(bits, baud_rate=baud_rate)
            progress.progress(75, text="Generating visualizations...")
            time.sleep(0.2)

            duration = len(waveform) / DEFAULT_SAMPLE_RATE
            progress.progress(100, text="✅ Complete!")

        # Results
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

        # Visualizations
        tab1, tab2 = st.tabs(["📈 Waveform", "🌈 Spectrogram"])

        with tab1:
            fig = create_waveform_plot(waveform, DEFAULT_SAMPLE_RATE, "Modulated FSK Signal")
            st.pyplot(fig)
            plt.close(fig)

        with tab2:
            fig = create_spectrogram_plot(waveform, DEFAULT_SAMPLE_RATE, "FSK Spectrogram — Tone Frequencies")
            st.pyplot(fig)
            plt.close(fig)

        # Store for pipeline test
        st.session_state['last_waveform'] = waveform
        st.session_state['last_bits'] = bits
        st.session_state['last_message'] = message


def _render_pipeline_test(baud_rate, snr_db, fec_nsym):
    """Render the full pipeline test (encode → channel → decode)."""
    st.markdown("## 🔬 Full Pipeline Test")
    st.markdown("*Simulates the complete send → channel → receive pipeline offline*")

    message = st.text_input("Test Message", value="safe, at shelter B")

    if st.button("🧪 Run Full Pipeline Test", type="primary", use_container_width=True):
        payload = message.encode('utf-8')

        # === SENDER ===
        progress = st.progress(0, text="📤 Framing...")

        framed = frame(payload)
        progress.progress(10, text="📤 Applying FEC...")

        fec_bytes = fec_encode(framed, nsym=fec_nsym)
        bits = bytes_to_bits(fec_bytes)
        progress.progress(20, text="📤 FSK modulating...")

        waveform = modulate(bits, baud_rate=baud_rate)
        progress.progress(30, text="📡 Simulating channel...")

        # === CHANNEL ===
        impaired = simulate_channel(waveform, DEFAULT_SAMPLE_RATE, snr_db=snr_db, seed=42)
        progress.progress(50, text="📥 Demodulating...")

        # === RECEIVER ===
        recovered_bits = demodulate(impaired, baud_rate=baud_rate)
        progress.progress(70, text="📥 FEC decoding...")

        if recovered_bits is None:
            progress.progress(100, text="❌ Failed — sync not found")
            st.markdown("""
            <div class="error-box">
                <h3 style="color: #FF6B6B; margin-top: 0;">❌ Sync Pattern Not Found</h3>
                <p style="color: #CC8888;">The demodulator could not find the sync pattern in the received signal.
                Try increasing the SNR or lowering the baud rate.</p>
            </div>
            """, unsafe_allow_html=True)
            return

        recovered_bytes = bits_to_bytes(recovered_bits[:len(bits)])
        decoded = fec_decode(recovered_bytes, nsym=fec_nsym)
        progress.progress(85, text="📥 Unframing...")

        if decoded is None:
            progress.progress(100, text="❌ Failed — FEC decode error")
            st.markdown("""
            <div class="error-box">
                <h3 style="color: #FF6B6B; margin-top: 0;">❌ FEC Decode Failed</h3>
                <p style="color: #CC8888;">Error correction could not recover the data.
                Try increasing FEC symbols or SNR.</p>
            </div>
            """, unsafe_allow_html=True)
            return

        rec_payload, msg_type, ok = unframe(decoded)
        progress.progress(100, text="✅ Complete!")

        if ok:
            decoded_text = rec_payload.decode('utf-8', errors='replace')
            st.markdown(f"""
            <div class="success-box">
                <h3 style="color: #00FF88; margin-top: 0;">✅ Message Decoded Successfully!</h3>
                <p style="color: #AACCAA; font-size: 1.3rem;">
                    Decoded: "<strong>{decoded_text}</strong>"
                </p>
                <p style="color: #88AA88;">
                    Channel: SNR={snr_db} dB | Baud: {baud_rate} bps | FEC: RS({fec_nsym})
                </p>
            </div>
            """, unsafe_allow_html=True)

            match = decoded_text == message
            if match:
                st.balloons()
        else:
            st.markdown("""
            <div class="error-box">
                <h3 style="color: #FF6B6B; margin-top: 0;">❌ Frame Validation Failed</h3>
                <p style="color: #CC8888;">CRC checksum mismatch after FEC recovery.</p>
            </div>
            """, unsafe_allow_html=True)

        # Visualizations
        st.markdown("### 📊 Signal Comparison")
        col1, col2 = st.columns(2)

        with col1:
            st.markdown("**Clean Signal (Sender)**")
            fig = create_waveform_plot(waveform[:DEFAULT_SAMPLE_RATE * 2], DEFAULT_SAMPLE_RATE, "Original")
            st.pyplot(fig)
            plt.close(fig)

        with col2:
            st.markdown("**After Channel (Receiver)**")
            fig = create_waveform_plot(impaired[:DEFAULT_SAMPLE_RATE * 2], DEFAULT_SAMPLE_RATE,
                                      f"After Channel (SNR={snr_db}dB)")
            st.pyplot(fig)
            plt.close(fig)

        # Spectrograms
        col3, col4 = st.columns(2)
        with col3:
            fig = create_spectrogram_plot(waveform, DEFAULT_SAMPLE_RATE, "Clean Spectrogram")
            st.pyplot(fig)
            plt.close(fig)
        with col4:
            fig = create_spectrogram_plot(impaired, DEFAULT_SAMPLE_RATE, "Impaired Spectrogram")
            st.pyplot(fig)
            plt.close(fig)


def _render_channel_analysis(baud_rate, snr_db):
    """Render channel analysis / BER measurement mode."""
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

                    # Check full pipeline success
                    rec_bytes = bits_to_bytes(recovered[:len(bits)])
                    decoded = fec_decode(rec_bytes)
                    if decoded is not None:
                        rec_payload, _, ok = unframe(decoded)
                        if ok and rec_payload == payload:
                            successes += 1

            ber_results.append(np.mean(bers))
            success_rates.append(successes / trials * 100)
            progress.progress((idx + 1) / len(snr_values))

        # Plot results
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
        fig.patch.set_facecolor('#0E1117')

        # BER plot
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

        # Success rate plot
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

        # Results table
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
