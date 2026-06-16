# Tactical Compass

Tactical Compass is a Windows audio-visual overlay for players with single-side hearing loss. It shows simple directional arcs so nearby game sounds are easier to locate without adding visual clutter near the crosshair.

## Visual Signals

- Green: footsteps / low-frequency movement
- Red: big sounds such as firing and explosions

The overlay includes a closest-sound priority setting so crowded audio favors the strongest nearby cue instead of showing too much at once.

## Run On Windows

1. Install Python 3.12 from https://www.python.org/downloads/
2. Download or clone this project.
3. Double-click `Run_TacticalCompass.bat`.

OR

Download the release and play rightaway

The first launch creates a local `.venv` folder and installs the required packages. Later launches should be faster.

## Requirements

- Windows
- Borderless or windowed game display mode
- A loopback-capable audio source
- Python 3.12

## Notes

This app uses a click-through overlay and game audio capture. Some anti-cheat systems may treat overlay tools cautiously, so use responsibly.

The source-app version is recommended for sharing because unsigned packaged `.exe` builds can be flagged or deleted by Windows Defender.
