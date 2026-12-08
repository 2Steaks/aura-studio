# Quiet Orbit voice take

The piece's only layer is two real Freesound recordings, processed into one 240 s stereo take:

- `chant.mp3` by christislord, sound 482679, CC BY 4.0
- `01 Ohm 3 voices.wav` by ellenmentor, sound 395402, CC BY 4.0

Both are downloaded as Freesound previews (lossy). The take mixes the chant with the ohm 6 dB under it,
loops each source with 8 s crossfades, high-passes at 40 Hz, and applies the 6 s stereo swing at width 0.9
(3 s to each side; the quiet side stays about 12.8 dB down, not silent).

Rebuild with:

```sh
python assets/composed/quiet-orbit-voice/process.py chant.mp3 ohm3.mp3 assets/library/quiet-orbit-voice-real-v3.wav
```

The catalogue pins the result by sha256. The Freesound originals should replace the previews before release.
