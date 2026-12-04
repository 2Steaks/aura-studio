"""Catalogue intake checks found by listening: loops, machine tones."""
import numpy as np

from soundscape.catalogue import FRAME_S, harmonic_whine, loop_period, steady_tone_runs


def _envelope(seconds, rng):
    # a level envelope with slow swells and fast detail, like a rain bed
    t = np.arange(int(seconds / FRAME_S)) * FRAME_S
    return -30 + 4 * np.sin(2 * np.pi * t / 47) + rng.normal(0, 2, len(t))


def test_loop_period_finds_a_looped_upload():
    rng = np.random.default_rng(1)
    clip = _envelope(200, rng)
    gap = _envelope(3, rng)                                   # uploader's copies need not abut exactly
    looped = np.concatenate([clip, gap, clip, clip])
    lag, ncc = loop_period(looped)
    assert ncc > 0.9 and min(abs(lag - 203), abs(lag - 403), abs(lag - 200)) < 2   # any later copy


def test_loop_period_ignores_a_genuine_take():
    assert loop_period(_envelope(600, np.random.default_rng(2))) is None


def test_harmonic_whine_and_runs():
    sr = 16000
    f = np.arange(sr // 2 + 1)                                # 1 Hz bins, as welch(nperseg=sr) gives
    psd = np.ones(len(f))
    for k in range(1, 7):
        psd[750 * k] = 10.0             # 10 dB lines at 750 Hz and its harmonics
    assert harmonic_whine(psd, sr)[0] == 750
    assert steady_tone_runs([None, 600, 602, 598, None, 900]) == [(1, 3, 600.0)]
    assert steady_tone_runs([600, 900, 1200, 600]) == []     # birdsong: pitch keeps moving
