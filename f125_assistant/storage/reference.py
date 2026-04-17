"""Save/load reference laps as JSON per track_id."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, cast

from f125_assistant.models.lap import Lap, ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample

log = logging.getLogger(__name__)


def _lap_to_dict(lap: Lap) -> dict[str, Any]:
    return {
        "lap_num": lap.lap_num,
        "track_id": lap.track_id,
        "lap_time_ms": lap.lap_time_ms,
        "sector_times_ms": list(lap.sector_times_ms),
        "is_valid": lap.is_valid,
        "is_pit_lap": lap.is_pit_lap,
        "samples": [
            {
                "timestamp": s.timestamp,
                "session_time": s.session_time,
                "lap_distance": s.lap_distance,
                "lap_num": s.lap_num,
                "speed_kph": s.speed_kph,
                "throttle": s.throttle,
                "brake": s.brake,
                "steer": s.steer,
                "gear": s.gear,
                "rpm": s.rpm,
                "drs": s.drs,
                "current_lap_time_ms": s.current_lap_time_ms,
                "sector": s.sector,
                "car_position": s.car_position,
                "world_x": s.world_x,
                "world_z": s.world_z,
            }
            for s in lap.samples
        ],
    }


def _lap_from_dict(d: dict[str, Any]) -> Lap:
    samples = [
        TelemetrySample(
            timestamp=s["timestamp"],
            session_time=s["session_time"],
            lap_distance=s["lap_distance"],
            lap_num=s["lap_num"],
            speed_kph=s["speed_kph"],
            throttle=s["throttle"],
            brake=s["brake"],
            steer=s["steer"],
            gear=s["gear"],
            rpm=s["rpm"],
            drs=s["drs"],
            current_lap_time_ms=s["current_lap_time_ms"],
            sector=s["sector"],
            car_position=s["car_position"],
            world_x=s.get("world_x", 0.0),
            world_z=s.get("world_z", 0.0),
        )
        for s in d["samples"]
    ]
    return Lap(
        lap_num=d["lap_num"],
        track_id=d["track_id"],
        samples=samples,
        lap_time_ms=d["lap_time_ms"],
        sector_times_ms=cast("tuple[int, int, int]", tuple(int(x) for x in d["sector_times_ms"])),
        is_valid=d["is_valid"],
        is_pit_lap=d["is_pit_lap"],
    )


def _path(reference_dir: str, track_id: int) -> str:
    return os.path.join(reference_dir, f"{track_id}_best.json")


def save_reference_sync(lap: Lap, reference_dir: str) -> None:
    os.makedirs(reference_dir, exist_ok=True)
    path = _path(reference_dir, lap.track_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(_lap_to_dict(lap), f, indent=2)
    log.info(
        "Saved reference lap for track %d -> %s (%.3fs)",
        lap.track_id,
        path,
        lap.lap_time_ms / 1000,
    )


def load_reference_sync(track_id: int, reference_dir: str) -> ReferenceLap | None:
    path = _path(reference_dir, track_id)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        lap = _lap_from_dict(d)
        ref = ReferenceLap.from_lap(lap)
        log.info("Loaded reference lap for track %d: %.3fs", track_id, lap.lap_time_ms / 1000)
        return ref
    except Exception:
        log.exception("Failed to load reference lap from %s", path)
        return None


async def save_reference(lap: Lap, reference_dir: str) -> None:
    await asyncio.to_thread(save_reference_sync, lap, reference_dir)


async def load_reference(track_id: int, reference_dir: str) -> ReferenceLap | None:
    return await asyncio.to_thread(load_reference_sync, track_id, reference_dir)
