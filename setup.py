from setuptools import setup, find_packages

setup(
    name="acoustic-relay",
    version="0.1.0",
    description="Acoustic Voice-Call Data Relay — send small data payloads over GSM voice calls using FSK modulation",
    author="Acoustic Relay Team",
    license="MIT",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "numpy>=1.24.0",
        "scipy>=1.10.0",
        "reedsolo>=1.7.0",
        "sounddevice>=0.4.6",
        "streamlit>=1.28.0",
        "matplotlib>=3.7.0",
    ],
    extras_require={
        "dev": ["pytest>=7.0.0"],
    },
    entry_points={
        "console_scripts": [
            "acoustic-send=app.cli:send_main",
            "acoustic-listen=app.cli:listen_main",
        ],
    },
)
