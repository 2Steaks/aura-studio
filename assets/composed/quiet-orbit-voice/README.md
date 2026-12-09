# Quiet Orbit voice take

The piece's only layer is two official Freesound recordings, processed into one 240 s stereo take:

- `CHOIR_Serbian_Orthodox_Ambience_` by SignatureSoundsOrg, sound 869824, **CC0**, 96 kHz
- `01 Ohm 3 voices.wav` by ellenmentor, sound 395402, **CC BY 4.0**, 44.1 kHz

No preview MP3 is used. The take slowly compresses the choir (3 s RMS range 6.7 dB), mixes the ohm 6 dB
under it, loops each source with 8 s crossfades, high-passes at 40 Hz, and applies the 6 s stereo swing at
width 0.9 (3 s to each side; the quiet side stays about 12.8 dB down, not silent).

Rebuild with:

```sh
python assets/composed/quiet-orbit-voice/process.py serbian.wav ohm.wav assets/library/quiet-orbit-voice-official-v1.wav
```

The catalogue pins the result by sha256. The singers' credit: SignatureSoundsOrg (CC0) and ellenmentor /
freesound.org (CC BY 4.0).
