"""Soundtracks as references (ADR-029): the analysis finds music and hiss, keeps no audio, and the copy checks
catch reused audio (even mixed under other layers) and reused chord movement (even transposed and re-voiced)
while independent material stays clear."""
import json

import numpy as np
import pytest
import soundfile as sf

from soundscape import soundtrack as T
from soundscape.__main__ import main
from soundscape.manifest import validate

SR = T.SR
rng = np.random.default_rng(7)


def noise_bed(seconds, seed):
    """A textured noise bed: broadband noise whose level wanders irregularly (a stand-in for a field recording)."""
    r = np.random.default_rng(seed)
    n = int(seconds * SR)
    env = np.repeat(r.normal(0, 1, n // 2400 + 1), 2400)[:n]
    env = np.exp(0.4 * np.convolve(env, np.ones(9600) / 9600 * 8, mode="same"))
    return np.stack([r.normal(0, 0.05, n) * env] * 2, 1)


def chords(progression, seconds, bpm=80, transpose=0, voicing=0):
    """Sine chords, one per bar, with a pulse on each beat."""
    bar = int(SR * 4 * 60 / bpm)
    out = []
    i = 0
    while len(out) * bar < seconds * SR:
        t = np.arange(bar) / SR
        notes = [m + transpose + (12 if voicing and k == 0 else 0) for k, m in enumerate(progression[i % len(progression)])]
        beat = 1 - 0.6 * ((t * bpm / 60) % 1)
        out.append(sum(np.sin(2 * np.pi * 440 * 2 ** ((m - 69) / 12) * t) for m in notes) * 0.05 * beat)
        i += 1
    y = np.concatenate(out)[: int(seconds * SR)]
    return np.stack([y, y], 1)


PROG = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]          # Am F C G
OTHER = [[50, 53, 57], [55, 58, 62], [52, 55, 59], [57, 61, 64]]         # Dm Gm Em A


def test_music_hint_and_tempo():
    x = chords(PROG, 90)
    feat, on = T.frame_features(x), T.onset_envelope(x)
    h = T.layer_hints(feat, on, 0, 90)
    assert h["music"]["likely"] and not h["tonal_calls"]["likely"]
    assert abs(h["music"]["tempo"]["bpm"] - 80) < 3
    n = np.stack([np.random.default_rng(1).normal(0, 0.05, 90 * SR)] * 2, 1)          # steady hiss
    hn = T.layer_hints(T.frame_features(n), T.onset_envelope(n), 0, 90)
    assert not hn["music"]["likely"] and hn["steady_hiss"]["likely"]


def test_key():
    k = T.key_of(T.frame_features(chords(PROG, 40))["chroma"])
    assert (k["key"], k["mode"]) in {("C", "major"), ("A", "minor")}


def test_audio_copy_found_under_a_mix_and_independent_clear():
    bed = noise_bed(120, 2)
    soundtrack = 0.5 * bed + chords(PROG, 120)
    ref = T.envelope_fingerprint(soundtrack)
    reused = T.audio_similarity(T.envelope_fingerprint(0.3 * bed[20 * SR:100 * SR]), ref)["max"]   # quieter, a stretch of it
    independent = T.audio_similarity(T.envelope_fingerprint(noise_bed(80, 3)), ref)["max"]
    assert reused >= T.AUDIO_COPY > T.AUDIO_REVIEW > independent


def test_chord_movement_copy_found_transposed_and_revoiced():
    ref = T.frame_features(chords(PROG, 96))["chroma"]
    same = T.chroma_similarity(T.frame_features(chords(PROG, 96, bpm=80, transpose=3, voicing=1))["chroma"], ref)["max"]
    other = T.chroma_similarity(T.frame_features(chords(OTHER, 96))["chroma"], ref)["max"]
    assert same >= T.CHROMA_COPY and other < T.CHROMA_REVIEW


def test_fingerprints_round_trip():
    a = rng.normal(-30, 10, (5, 200))
    b = T._unpack(T._pack(a, 2.0, -60.0, np.int8))
    assert np.max(np.abs(np.clip(a, -124, 3.5) - b)) <= 0.25 + 1e-9


def test_analyse_and_compare_cli(tmp_path, capsys):
    track = tmp_path / "track.wav"
    sf.write(track, 0.5 * noise_bed(240, 4) + np.concatenate([np.zeros((120 * SR, 2)), chords(PROG, 120)]), SR, subtype="PCM_16")
    assert main(["soundtrack", "analyse", str(track), "--id", "test-track", "--dir", str(tmp_path / "st")]) == 0
    out = capsys.readouterr().out
    assert "test-track: 240 s" in out and "music" in out
    files = {p.name for p in (tmp_path / "st" / "test-track").iterdir()}
    assert files == {"profile.json", "spectrogram.png"}                     # numbers and a picture, no audio
    prof = json.loads((tmp_path / "st" / "test-track" / "profile.json").read_text())
    assert len(prof["sections"]) >= 2 and prof["sections"][-1]["hints"]["music"]["likely"]
    assert (tmp_path / "st" / "test-track" / "spectrogram.png").read_bytes()[:4] == b"\x89PNG"
    # the soundtrack against itself is a copy (exit 2); independent noise is clear (exit 0)
    assert main(["soundtrack", "compare", str(track), "--id", "test-track", "--dir", str(tmp_path / "st")]) == 2
    other = tmp_path / "other.wav"
    sf.write(other, noise_bed(60, 5), SR, subtype="PCM_16")
    assert main(["soundtrack", "compare", str(other), "--id", "test-track", "--dir", str(tmp_path / "st"), "--asset"]) == 0


def test_brief_reference_in_schema():
    m = json.loads(open("examples/woodland-endless/manifest.json").read())
    m["brief"]["reference"] = {"id": "calm-sea", "file": "calm sea.mp3", "sha256": "a" * 64, "closeness": "close"}
    assert validate(m).ok(strict=True)
    m["brief"]["reference"]["closeness"] = "exact"
    assert not validate(m).ok()


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="needs FFmpeg")
def test_undecodable_file_falls_back_to_ffmpeg(tmp_path, monkeypatch):
    """A WhatsApp MP3 that libsndfile gave up on (2026-12-06) still loads, through FFmpeg."""
    import subprocess
    wav, mp3 = tmp_path / "a.wav", tmp_path / "a.mp3"
    sf.write(wav, chords(PROG, 6), SR, subtype="PCM_16")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), str(mp3)], check=True)

    def refuse(*a, **k):
        raise sf.LibsndfileError(0, "Internal psf_fseek() failed.")
    monkeypatch.setattr(T.sf, "read", refuse)
    x = T.load(mp3)
    assert x.shape[1] == 2 and abs(len(x) / SR - 6) < 0.2
