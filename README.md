# welcome

Welcome Home AI: greets you out loud with a natural AI voice when you get home.

It watches one Bluetooth device: your phone, or a speaker you switch on when you walk in. When that device comes back, it plays the greeting for the time of day (morning, afternoon, evening or night) in a Microsoft neural voice, with a soft "system online" chime and a light echo that makes it sound like an AI in a lab. If the device is a speaker, the greeting plays through it.

## Quick start

```
pip install edge-tts pygame numpy
python3 welcome_home.py --setup    # pick your phone or speaker from your paired devices
python3 welcome_home.py --test     # hear a greeting now
python3 welcome_home.py            # start watching (Ctrl+C to stop)
```

On Linux it uses BlueZ (`bluetoothctl`, `hcitool`) to find the device, and PulseAudio (`pactl`) to send the sound to a speaker. On Windows and macOS it also needs `pyttsx3`, and it only notices the device when it connects.

## Settings

Everything you'd want to change is at the top of `welcome_home.py`:

- `YOUR_NAME`, `DEVICE_NAME`
- `VOICE`, `VOICE_RATE`, `VOICE_PITCH`
- `GREETINGS`: the text for each time of day
- `LAB_ECHO`, `LAB_CHIME`, `LAB_HUM`: the lab sound
- `AWAY_MINUTES`: how long the device must be gone before you're greeted again (0 for a speaker, 10 for a phone)

## Start automatically on Linux

Save this as `~/.config/systemd/user/welcome-home.service`, with your own paths:

```
[Unit]
Description=Welcome Home AI greeter
After=pulseaudio.service

[Service]
ExecStart=/path/to/welcome/.venv/bin/python /path/to/welcome/welcome_home.py
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
```

Then run `systemctl --user enable --now welcome-home`. After you change a setting, run `systemctl --user restart welcome-home`.
