"""Turn recordings into an AURA recorded set (ADR 0026): the owner's own, or CC0 / public-domain / CC BY ones
found online. It listens to nothing; it measures, cuts and reports, and the owner's ears decide.

    python tools/aura/recorded/ingest.py <file>... --set whales --as phrases --licence CC-BY-4.0 \\
        --credit "Humpback song, MBARI MARS hydrophone (CC BY 4.0)" [--count 8] [--seconds 40] \\
        [--part harmonic|percussive|low|high] [--versions pitch,dark,reverse,granular] [--dry-run]

What it makes, `--as`:
  bed        steady stretches (little change in level, few onsets): a floor to sequence under everything.
  phrases    the most active stretches (song, a passage of calls): sequenced in a seeded order.
  one-shots  single sounds cut at their onsets (a pop, a call, a drop), each to where it falls 30 dB under
             its peak: scattered by an events lane.
  auto       reports what each file holds and suggests one, writing nothing.

Breaking a recording into layers, `--part`: `harmonic` keeps the sustained, tonal part (whale song without
the reef's clicks), `percussive` the transients (the clicks without the song), by median-filtering an STFT
(Fitzgerald 2010); `low` and `high` split at 400 Hz. Applied to each cut clip, after selection.

New versions, `--versions` (each clip once more per name, all in the set): `pitch` (down 2 semitones, and so
a little slower), `dark` (low-passed at 1.5 kHz), `reverse` (for beds and one-shots, never phrases),
`granular` (a re-textured version of a bed: overlapping 80–250 ms grains drawn from it at random).

A long file is analysed at 8 kHz mono, frame by frame, and only the chosen clips are read again at full
quality. Writes renders/recorded/<set>/report.json and preview.wav (the clips one after another, with gaps),
then the set through `audiolib.write_set` (licence and budget checks), unless `--dry-run`.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audiolib  # noqa: E402

ANALYSIS_RATE = 8_000
FRAME_SECONDS = 0.05
VERSIONS = ('pitch', 'dark', 'reverse', 'granular')


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0',
                          str(path)], capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def analyse(path):
    """Frame RMS (dB) and spectral flux at 8 kHz mono: the map clips are chosen from."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '1', '-ar',
                          str(ANALYSIS_RATE), '-'], capture_output=True, check=True).stdout
    mono = np.frombuffer(raw, dtype=np.float32)
    hop = int(FRAME_SECONDS * ANALYSIS_RATE)
    frames = len(mono) // hop
    shaped = mono[:frames * hop].reshape(frames, hop)
    level = 10 * np.log10(np.mean(shaped.astype(np.float64) ** 2, axis=1) + 1e-20)
    spectrum = np.abs(np.fft.rfft(shaped * np.hanning(hop), axis=1))
    flux = np.concatenate([[0], np.sum(np.maximum(0, np.diff(spectrum, axis=0)), axis=1)])
    return level, flux


def read_clip(path, start, seconds):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{start:.3f}', '-t', f'{seconds:.3f}', '-i', str(path),
                          '-f', 'f32le', '-ac', '2', '-ar', str(audiolib.RATE), '-'], capture_output=True,
                         check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def windows(level, flux, seconds, count, want):
    """The `count` best non-overlapping windows of `seconds`: `active` (loudest above the floor) or `steady`
    (least change in level and fewest onsets, yet not silent)."""
    span = max(1, int(seconds / FRAME_SECONDS))
    if len(level) < span:
        return []
    floor = np.percentile(level, 10)
    kernel = np.ones(span) / span
    mean = np.convolve(level, kernel, mode='valid')
    spread = np.sqrt(np.maximum(0, np.convolve(level ** 2, kernel, mode='valid') - mean ** 2))
    onsets = np.convolve(flux > np.percentile(flux, 95), kernel, mode='valid')
    if want == 'active':
        score = mean - floor
    else:
        audible = mean > floor + 3
        score = np.where(audible, -(spread + 20 * onsets), -np.inf)
    chosen = []
    for start in np.argsort(score)[::-1]:
        if not np.isfinite(score[start]):
            break
        if all(abs(start - other) >= span for other in chosen):
            chosen.append(int(start))
        if len(chosen) == count:
            break
    return sorted(chosen), span


def onsets(level, flux, count, min_gap=0.5):
    """Onset frames: flux peaks over its 97th percentile, a sound clearly above the floor, spaced apart,
    the strongest `count`."""
    floor = np.percentile(level, 10)
    threshold = np.percentile(flux, 97)
    peaks = [i for i in range(1, len(flux) - 1)
             if flux[i] > threshold and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]
             and level[min(len(level) - 1, i + 2)] > floor + 10]
    gap = int(min_gap / FRAME_SECONDS)
    chosen = []
    for i in sorted(peaks, key=lambda i: flux[i], reverse=True):
        if all(abs(i - other) >= gap for other in chosen):
            chosen.append(i)
        if len(chosen) == count:
            break
    return sorted(chosen)


def trim_one_shot(clip, max_seconds=3.0):
    """From just before the onset to where the level stays 30 dB under its peak."""
    envelope = np.abs(clip).max(axis=1)
    peak = envelope.max() or 1.0
    onset = int(np.argmax(envelope > 0.05 * peak))
    start = max(0, onset - int(0.005 * audiolib.RATE))
    smooth = np.convolve(envelope, np.ones(480) / 480, mode='same')
    above = np.nonzero(smooth > peak * 10 ** (-30 / 20))[0]
    end = min(int(above[-1]) if len(above) else len(clip), start + int(max_seconds * audiolib.RATE))
    return audiolib.fade(clip[start:end], 0.005, min(0.2, (end - start) / audiolib.RATE / 4))


def stft(signal, size=2048, hop=512):
    window = np.hanning(size)
    frames = 1 + max(0, len(signal) - size) // hop
    return np.array([np.fft.rfft(window * signal[i * hop:i * hop + size]) for i in range(frames)]), window


def istft(spectrum, window, length, hop=512):
    size = len(window)
    out = np.zeros(length + size)
    norm = np.zeros(length + size)
    for i, frame in enumerate(spectrum):
        out[i * hop:i * hop + size] += np.fft.irfft(frame, size) * window
        norm[i * hop:i * hop + size] += window ** 2
    return (out / np.maximum(norm, 1e-8))[:length]


def median_filter(values, width, axis):
    pad = width // 2
    padded = np.pad(values, [(pad, pad) if a == axis else (0, 0) for a in range(values.ndim)], mode='edge')
    stacked = np.stack([np.take(padded, range(k, k + values.shape[axis]), axis=axis) for k in range(width)])
    return np.median(stacked, axis=0)


def part_of(clip, part):
    """One layer of a clip: harmonic or percussive (soft masks from median filters across time and across
    frequency), or low or high (a 400 Hz split)."""
    out = np.zeros_like(clip)
    for channel in range(clip.shape[1]):
        signal = clip[:, channel]
        if part in ('low', 'high'):
            spectrum = np.fft.rfft(signal)
            freqs = np.fft.rfftfreq(len(signal), 1 / audiolib.RATE)
            spectrum *= (freqs < 400) if part == 'low' else (freqs >= 400)
            out[:, channel] = np.fft.irfft(spectrum, len(signal))
            continue
        spectrum, window = stft(signal)
        magnitude = np.abs(spectrum)
        across_time = median_filter(magnitude, 17, axis=0)
        across_freq = median_filter(magnitude, 17, axis=1)
        mask = across_time ** 2 / (across_time ** 2 + across_freq ** 2 + 1e-12)
        if part == 'percussive':
            mask = 1 - mask
        out[:, channel] = istft(spectrum * mask, window, len(signal))
    return out


def version(clip, name, kind, rng):
    if name == 'pitch':
        # Down two semitones by resampling: lower and a little slower, as a slower tape.
        ratio = 2 ** (2 / 12)
        positions = np.arange(0, len(clip) - 1, 1 / ratio)
        return np.stack([np.interp(positions, np.arange(len(clip)), clip[:, c]) for c in range(clip.shape[1])],
                        axis=1)
    if name == 'dark':
        spectrum = np.fft.rfft(clip, axis=0)
        freqs = np.fft.rfftfreq(len(clip), 1 / audiolib.RATE)
        spectrum *= (1 / np.sqrt(1 + (freqs / 1500) ** 4))[:, None]
        return np.fft.irfft(spectrum, len(clip), axis=0)
    if name == 'reverse':
        return None if kind == 'phrases' else clip[::-1].copy()
    if name == 'granular':
        if kind != 'bed':
            return None
        out = np.zeros_like(clip)
        position = 0
        while position < len(clip):
            size = int(rng.uniform(0.08, 0.25) * audiolib.RATE)
            source = int(rng.integers(0, max(1, len(clip) - size)))
            grain = clip[source:source + size] * np.hanning(size)[:, None]
            end = min(len(out), position + size)
            out[position:end] += grain[:end - position]
            position += size // 2
        return out
    raise SystemExit(f'unknown version {name!r}: one of {VERSIONS}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--set', required=True)
    parser.add_argument('--as', dest='kind', choices=('bed', 'phrases', 'one-shots', 'auto'), default='auto')
    parser.add_argument('--licence', default='own-recording')
    parser.add_argument('--credit')
    parser.add_argument('--count', type=int, default=8, help='clips to cut across all files')
    parser.add_argument('--seconds', type=float, default=40, help='length of a bed or phrase clip')
    parser.add_argument('--part', choices=('harmonic', 'percussive', 'low', 'high'))
    parser.add_argument('--versions', default='', help=f'comma-separated: {", ".join(VERSIONS)}')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    rng = np.random.default_rng(20261201)
    out = audiolib.ROOT / 'renders' / 'recorded' / args.set
    out.mkdir(parents=True, exist_ok=True)

    report = {'set': args.set, 'as': args.kind, 'part': args.part, 'files': []}
    clips, mono_all = [], True
    per_file = max(1, -(-args.count // len(args.files)))
    for path in args.files:
        level, flux = analyse(path)
        floor = float(np.percentile(level, 10))
        active = float(np.mean(level > floor + 6))
        transient = float(np.mean(flux > np.percentile(flux, 95) * 1.5))
        mono = bool(audiolib.is_mono(read_clip(path, 0, min(30, duration(path)))))
        mono_all = mono_all and mono
        suggestion = 'one-shots' if active < 0.15 else 'phrases' if active > 0.4 else 'bed'
        entry = {'file': str(path), 'seconds': round(len(level) * FRAME_SECONDS, 1),
                 'noiseFloorDb': round(floor, 1), 'activeShare': round(active, 2),
                 'transientShare': round(transient, 3), 'mono': mono, 'suggests': suggestion, 'clips': []}
        report['files'].append(entry)
        if args.kind == 'auto':
            continue
        if args.kind == 'one-shots':
            for frame in onsets(level, flux, per_file):
                start = max(0.0, frame * FRAME_SECONDS - 0.1)
                clip = trim_one_shot(read_clip(path, start, 3.2))
                clips.append(clip)
                entry['clips'].append({'at': round(start, 2), 'seconds': round(len(clip) / audiolib.RATE, 2)})
        else:
            found = windows(level, flux, args.seconds, per_file, 'active' if args.kind == 'phrases' else 'steady')
            if not found:
                print(f'{path}: shorter than {args.seconds} s, nothing cut')
                continue
            starts, _ = found
            for frame in starts:
                start = frame * FRAME_SECONDS
                clip = audiolib.fade(read_clip(path, start, args.seconds), 2.0, 3.0)
                clips.append(clip)
                entry['clips'].append({'at': round(start, 1), 'seconds': args.seconds})

    if args.kind == 'auto':
        for each in report['files']:
            print(f"{each['file']}: {each['seconds']} s, floor {each['noiseFloorDb']} dB, active "
                  f"{each['activeShare']:.0%}, {'mono' if each['mono'] else 'stereo'}: suggests --as {each['suggests']}")
        (out / 'report.json').write_text(json.dumps(report, indent=1))
        return
    if args.part:
        clips = [part_of(clip, args.part) for clip in clips]
    originals = list(clips)
    for name in filter(None, args.versions.split(',')):
        made = [version(clip, name.strip(), args.kind, rng) for clip in originals]
        clips += [each for each in made if each is not None]
    clips = clips[:max(args.count * 4, args.count)]
    report['clips'] = len(clips)
    (out / 'report.json').write_text(json.dumps(report, indent=1))

    gap = np.zeros((audiolib.RATE, 2))
    preview = np.concatenate([part for clip in clips for part in (clip, gap)]) if clips else gap
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(audiolib.RATE), '-ac', '2', '-i', '-',
                    str(out / 'preview.wav')], input=preview.astype(np.float32).tobytes(), check=True)
    print(f'{len(clips)} clips; report {out / "report.json"}; listen: {out / "preview.wav"}')
    if args.dry_run:
        return
    audiolib.write_set(args.set, args.kind, clips, licence=args.licence, credit=args.credit, mono=mono_all)


if __name__ == '__main__':
    main()
