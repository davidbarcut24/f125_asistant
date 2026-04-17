# F1 Telemetry Coach

Real-time AI-style coaching for F1 23/25 using live UDP telemetry — one actionable instruction at a time, delivered before the corner.

## Architecture

Pipeline: **Ingest → Parse → Track → Analyze → Feedback**

```
UDP Socket (port 20777)
       │
  [UDP Listener]          raw bytes
       │
  [Packet Parser]         typed dataclasses (selective: packets 0, 2, 6)
       │
  [Session Manager]       lap tracking, reset detection, sample merging
       │
  [Lap Store] ──────────── [Reference Lap DB] (JSON per track)
       │                          │
  [Analysis Engine] ◄─────────────┘  distance-aligned comparison
       │
  [Feedback Engine]       zone grouping, conflict resolution, scoring
       │
  [Console Output]        single coaching instruction (Rich terminal)
```

All stages run as concurrent `asyncio` tasks connected by bounded `asyncio.Queue` with drop-oldest backpressure. Target latency: <50ms from packet arrival to feedback display.

## Features

- Real-time UDP telemetry parsing (F1 23/25 binary struct layout)
- Distance-aligned lap comparison — all analysis uses `lap_distance` in metres, not time
- Pre-computed `BrakingZone` list per reference lap for O(1) corner lookups
- State-machine braking detector (COASTING → BRAKING → TRAIL\_BRAKING)
- Stateful throttle detector (lift on straight, slow pickup after braking)
- Zone-based event grouping with conflict resolution (BRAKE\_EARLY vs BRAKE\_LATE dominant-delta rule)
- Magnitude-aware messages ("Brake slightly earlier" / "Brake much earlier")
- Predictive lookahead — warns about upcoming corners where you had issues last lap
- Auto-numbered corner labels (T1, T2…) with per-track name overrides (e.g. Monaco)
- Single-slot console — one instruction at a time, priority-gated replacement
- Reference lap persistence (JSON per track ID, auto-loaded on session start)
- Type-checked (`mypy --strict`), linted (`ruff`), formatted, CI-enforced

## Quick Start

```bash
# Install (terminal mode)
pip install -e ".[dev]"

# Run terminal UI (enable UDP telemetry in F1 game settings first — port 20777)
python -m f125_assistant

# Install + run the GUI dashboard (Dear PyGui window)
pip install -e ".[dev,gui]"
python -m f125_assistant --gui
```

In the game: **Settings → Telemetry Settings → UDP Telemetry → On, Port 20777, Format IP (your PC's IP)**.

## How It Works

1. **Ingest**: `AsyncUDPListener` receives 60Hz UDP datagrams and pushes raw bytes to a queue.
2. **Parse**: `decode_packet` reads only packet IDs 0, 2, 6 (motion, lap data, car telemetry). Each car's data is extracted by `playerCarIndex` offset — no full struct parse for 22 cars.
3. **Track**: `SessionManager` merges packets by `frame_identifier`, detects lap boundaries, pit stops, and session resets. `LapBuilder` accumulates samples into a `Lap`.
4. **Analyze**: `AnalysisEngine` smooths inputs via a ring buffer, runs `BrakingDetector` and `ThrottleDetector`, and emits `LapEvent` objects. Pre-computed `BrakingZone` list enables O(1) corner lookups. Predictive cues fire 100m before corners where the driver had issues last lap.
5. **Feedback**: `FeedbackEngine` groups events by braking zone, resolves conflicts, scores candidates (severity + delta magnitude + consistency bonus), and emits one `CoachingCue` per corner per lap. `ConsolePresenter` shows the single highest-priority active instruction.

## Project Structure

```
f125_assistant/
    __main__.py              # Entry point, asyncio task wiring
    config.py                # Settings (port, thresholds, game version)
    net/listener.py          # AsyncUDPListener
    packets/                 # Binary struct parsers (header, car telemetry, lap data)
        codec.py             # Version-aware dispatch
        registry.py          # (game_year, packet_id) → parser map
    models/                  # Core dataclasses
        telemetry.py         # TelemetrySample (slots)
        lap.py               # Lap, ReferenceLap with distance bucketing + braking zones
        events.py            # LapEvent, BrakingZone, CoachingCue, Severity
    session/
        manager.py           # Lap change detection, pit/reset handling, sample merging
        lap_builder.py       # Accumulates samples → finalized Lap
    analysis/
        comparator.py        # Distance-aligned delta (speed, time)
        engine.py            # Detector dispatch, smoothing, predictive lookahead
        detectors/
            braking.py       # State machine: brake point + pressure analysis
            throttle.py      # Lift on straight, slow throttle pickup
    feedback/
        engine.py            # Zone grouping, conflict resolution, scoring, magnitude messages
        console.py           # Rich terminal: single active coaching cue
    storage/reference.py     # Save/load reference laps as JSON per track
    utils/
        interpolation.py     # Distance-based linear interpolation
        ring_buffer.py       # Fixed-size smoothing buffer
```

## Testing

```bash
pytest tests/ -v
pytest tests/ -v --cov=f125_assistant --cov-report=term-missing
```

Tests cover: packet parsing, lap building, reference lap storage round-trips, braking/throttle detectors, feedback engine (zone grouping, conflict resolution, scoring, magnitude messages, corner labels, per-lap cooldowns).

## Tech Stack

- Python 3.11+ — `asyncio`, `struct`, `dataclasses`, `enum.StrEnum`
- [Rich](https://github.com/Textualize/rich) — terminal dashboard
- pytest + pytest-asyncio — test suite
- mypy (strict) + ruff — type checking and linting
- GitHub Actions — CI on every push
