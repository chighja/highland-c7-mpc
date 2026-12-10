# Highland C7

A tonewheel organ for the Akai MPC (VST2), by BIG1990.

- **Nine drawbars** (16', 5 1/3', 8', 4', 2 2/3', 2', 1 3/5', 1 1/3', 1') on 91 shared tonewheels, eight positions of 3 dB each. Harmonics past the top wheel fold down an octave, and keys that share a wheel add into it.
- **Ten wheel sets** (Classic, Clean, Mellow, Bright, Dark, Gritty, Worn, Fat, Hollow, Wide), plus key click, leakage, wheel drift and tuning.
- **Percussion**: 2nd or 3rd harmonic, fast or slow decay, soft or normal. It fires on the first key of a phrase and switches the 1' drawbar off.
- **Scanner vibrato and chorus**: V1/C1, V2/C2, V3/C3 with an adjustable rate.
- **Amp drive** (2x oversampled), a three-band EQ, and the BIG1990 **delay** and **reverb** (Room, Hall, Plate, Shimmer).
- **Rotary speaker**: horn and drum rotors with separate speed ramps, two microphones, stop / slow / fast, and adjustable rates, depth, spread and balance.
- 45 presets, levelled to sit together. **Preset glide:** changing preset eases the knobs, drawbars, EQ, rotary and effect levels to the new settings over one second; switches (percussion, vibrato type, wheel set, rotary speed) change at once.
- **Voicing** (new in 1.4.0): the organ's output rolloff, measured from B3 recordings and applied by default: flat to about 400 Hz, then a second-order low-pass near 950 Hz. At 0% the plugin is fully open, like 1.3.x.
- **Skin:** wood cheeks and louvred top, black panel, drawbars with 8-1 scales, rocker switches and a Vibrato/Chorus dial, over four pages (Drawbars, Tone, Rotary, Effects).

## MIDI

| Control | What it does |
|---|---|
| Mod wheel (CC 1) | Rotary fast while held at 64 or more |
| Sustain (CC 64) | Sustain |
| Expression (CC 11) | Output level |
| CC 12 to 20 | Drawbars 16' to 1' |

## Install

The MPC Live III is a 64-bit (aarch64) machine: use the aarch64 zip. Copy the extracted `BIG1990 - VST - Highland C7` folder into a folder named `VST2 Plugins` on the MPC's drive (see INSTALL.txt in the zip).

## Build

Built with the MPC Plugin SDK:

    python3 tools/gen.py                      # parameters and presets (src/params.inc, src/presets.inc)
    python3 tools/build.py plugins/HighlandC7

`tools/calibrate.py` re-levels the presets after the engine changes.

## Credits and licence

MIT, see LICENSE. The engine is written from scratch. "Highland C7" is an independent instrument and is not affiliated with, or endorsed by, any organ or speaker maker.
