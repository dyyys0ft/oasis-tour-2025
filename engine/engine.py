from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Callable

import pretty_midi
from basic_pitch.inference import predict

LANES = ["green", "red", "yellow", "blue", "orange"]

# A deterministic starter mapping. This is a game-chart mapping, not guitar
# fingering reconstruction. Replace/configure it to match your game's rules.
PITCH_CLASS_TO_LANE = {
    0: 0, 1: 0,       # C, C#
    2: 1, 3: 1,       # D, D#
    4: 2, 5: 2,       # E, F
    6: 3, 7: 3,       # F#, G
    8: 4, 9: 4, 10: 4, 11: 4,  # G#, A, A#, B
}


def separate_guitar(audio_path: Path, work_dir: Path, device: str = "cpu") -> Path:
    """Separate guitar with Demucs' experimental six-source model."""
    work_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "demucs",
        "-n", "htdemucs_6s",
        "--device", device,
        "-o", str(work_dir),
        str(audio_path),
    ]
    subprocess.run(cmd, check=True)
    expected = work_dir / "htdemucs_6s" / audio_path.stem / "guitar.wav"
    if expected.exists():
        return expected
    matches = list(work_dir.rglob("guitar.wav"))
    if matches:
        return matches[0]
    raise FileNotFoundError("Demucs completed but guitar.wav was not produced.")


def transcribe_guitar(guitar_path: Path, midi_path: Path) -> Path:
    """Run Spotify Basic Pitch on the isolated guitar stem."""
    midi_path.parent.mkdir(parents=True, exist_ok=True)
    _, midi_data, _ = predict(str(guitar_path))
    midi_data.write(str(midi_path))
    return midi_path


def _note_to_lane(pitch: int) -> int:
    return PITCH_CLASS_TO_LANE[int(pitch) % 12]


def midi_to_charts(
    midi_path: Path,
    output_dir: Path,
    source_name: str,
    min_duration: float = 0.055,
    min_velocity: int = 25,
    quantize_bpm: float | None = None,
) -> dict:
    """Convert MIDI notes to a 5-lane chart and derive four difficulty tiers."""
    midi = pretty_midi.PrettyMIDI(str(midi_path))
    raw = []

    for instrument in midi.instruments:
        if instrument.is_drum:
            continue
        for note in instrument.notes:
            if note.end - note.start < min_duration:
                continue
            if note.velocity < min_velocity:
                continue

            start = float(note.start)
            end = float(note.end)

            # Optional timing quantization. Off by default because a wrong BPM
            # estimate can damage sync; pass an explicit BPM if known.
            if quantize_bpm and quantize_bpm > 0:
                beat = 60.0 / quantize_bpm
                grid = beat / 4.0
                start = round(start / grid) * grid
                end = max(start + min_duration, round(end / grid) * grid)

            raw.append({
                "time": round(start, 4),
                "end": round(end, 4),
                "midi": int(note.pitch),
                "lane": _note_to_lane(note.pitch),
                "velocity": int(note.velocity),
            })

    raw.sort(key=lambda n: (n["time"], n["lane"]))

    # Group near-simultaneous pitches into chord events.
    grouped = []
    tolerance = 0.035
    for note in raw:
        if not grouped or note["time"] - grouped[-1]["time"] > tolerance:
            grouped.append({"time": note["time"], "notes": [note]})
        else:
            grouped[-1]["notes"].append(note)

    # Avoid duplicate lane hits within a chord; keep the strongest note.
    events = []
    for group in grouped:
        by_lane = {}
        for note in group["notes"]:
            old = by_lane.get(note["lane"])
            if old is None or note["velocity"] > old["velocity"]:
                by_lane[note["lane"]] = note
        events.append({
            "time": group["time"],
            "lanes": sorted(by_lane.keys()),
            "notes": [
                {
                    "lane": lane,
                    "color": LANES[lane],
                    "midi": by_lane[lane]["midi"],
                    "velocity": by_lane[lane]["velocity"],
                    "duration": round(
                        max(0.0, by_lane[lane]["end"] - group["time"]), 4
                    ),
                }
                for lane in sorted(by_lane)
            ],
        })

    # Difficulty generation is deterministic: progressively thin events and
    # simplify chords. It is a baseline; tune thresholds against your game.
    difficulty_rules = {
        "easy":   {"min_gap": 0.48, "max_lanes": 1},
        "medium": {"min_gap": 0.30, "max_lanes": 2},
        "hard":   {"min_gap": 0.18, "max_lanes": 3},
        "expert": {"min_gap": 0.00, "max_lanes": 5},
    }

    difficulties = {}
    for name, rule in difficulty_rules.items():
        selected = []
        last_time = -1e9
        for event in events:
            if event["time"] - last_time < rule["min_gap"]:
                continue
            notes = event["notes"][:rule["max_lanes"]]
            if not notes:
                continue
            selected.append({
                "time": event["time"],
                "lanes": [n["lane"] for n in notes],
                "notes": notes,
            })
            last_time = event["time"]
        difficulties[name] = selected

    chart = {
        "schema": "guitarhero-chart-v1",
        "source": source_name,
        "duration": round(float(midi.get_end_time()), 3),
        "lane_order": LANES,
        "transcription": "Basic Pitch MIDI transcription of Demucs guitar stem",
        "mapping": "Heuristic MIDI pitch-class to lane mapping; configure for game rules.",
        "difficulties": difficulties,
        "stats": {
            "transcribed_note_count": len(raw),
            "grouped_event_count": len(events),
            "difficulty_event_counts": {
                key: len(value) for key, value in difficulties.items()
            },
        },
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "chart.json"
    output_path.write_text(
        json.dumps(chart, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return chart


def run_pipeline(
    audio_path: Path,
    job_dir: Path,
    device: str = "cpu",
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Complete automatic pipeline: audio -> guitar stem -> MIDI -> chart."""
    def report(value: str):
        if progress:
            progress(value)

    job_dir.mkdir(parents=True, exist_ok=True)
    report("separating_guitar")
    guitar = separate_guitar(audio_path, job_dir / "stems", device)

    report("transcribing_guitar")
    midi_path = transcribe_guitar(guitar, job_dir / "transcription" / "guitar.mid")

    report("generating_chart")
    chart = midi_to_charts(
        midi_path,
        job_dir / "output",
        source_name=audio_path.name,
    )
    report("completed")
    return {
        "chart_path": str((job_dir / "output" / "chart.json").resolve()),
        "guitar_stem_path": str(guitar.resolve()),
        "midi_path": str(midi_path.resolve()),
        "stats": chart["stats"],
    }
