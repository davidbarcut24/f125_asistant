"""FeedbackEngine — zone grouping, conflict resolution, scoring, magnitude messages."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os

from f125_assistant.config import cfg
from f125_assistant.models.events import CoachingCue, LapEvent, Severity
from f125_assistant.models.lap import ReferenceLap

# Directory containing per-track corner name overrides (e.g. data/track_corners/5.json)
_CORNER_DIR = os.path.join("data", "track_corners")

log = logging.getLogger(__name__)

# ── Scoring ───────────────────────────────────────────────────────────────────
_SEVERITY_SCORE: dict[str, float] = {
    Severity.CRITICAL: 30.0,
    Severity.WARNING: 20.0,
    Severity.INFO: 10.0,
}

_EVENT_PRIORITY: dict[str, int] = {
    "BRAKE_LATE": 0,
    "BRAKE_EARLY": 1,
    "THROTTLE_LIFT": 2,
    "THROTTLE_SLOW_PICKUP": 3,
    "BRAKE_LIGHT": 4,
    "APPROACHING_ZONE": 5,
}

_CONSISTENCY_BONUS = 15.0  # pts when same issue seen at this zone last lap

# ── Message templates with magnitude slot ────────────────────────────────────
# {m} is filled with "slightly ", "significantly ", "much ", or ""
_MSG_TEMPLATE: dict[str, str] = {
    "BRAKE_LATE": "Brake {m}earlier",
    "BRAKE_EARLY": "Brake {m}later",
    "BRAKE_LIGHT": "Brake {m}harder",
    "THROTTLE_LIFT": "Stay on throttle",
    "THROTTLE_SLOW_PICKUP": "Get on power {m}sooner",
}

_BRAKE_EVENTS = {"BRAKE_LATE", "BRAKE_EARLY", "BRAKE_LIGHT"}
_THROTTLE_EVENTS = {"THROTTLE_LIFT", "THROTTLE_SLOW_PICKUP"}

_FLUSH_TIMEOUT = 0.5  # seconds before force-flushing a stale buffer


def _magnitude(event_type: str, delta: float | None) -> str:
    """Map delta magnitude to an adverb: 'slightly ', 'significantly ', 'much ', or ''."""
    if delta is None:
        return ""
    val = abs(delta)
    if event_type == "BRAKE_LIGHT":
        val *= 100.0  # 0.30 pressure → 30 (same scale as metres)
    if val < 25.0:
        return "slightly "
    if val < 50.0:
        return "significantly "
    return "much "


def _format_message(event_type: str, delta: float | None, fallback: str) -> str:
    tmpl = _MSG_TEMPLATE.get(event_type)
    if tmpl is None:
        return fallback
    return tmpl.format(m=_magnitude(event_type, delta))


class FeedbackEngine:
    """
    Pipeline per corner:
      1. Group   — buffer brake events by zone_id; process throttle events immediately
      2. Resolve — if BRAKE_EARLY and BRAKE_LATE both appear, keep the larger-delta
                   one; discard both if within 10m of each other (driver inconsistency)
      3. Score   — severity + |delta| + priority_bonus + consistency_bonus
      4. Select  — single highest-scoring winner that clears the zone cooldown
      5. Emit    — magnitude-aware coaching phrase, one per corner per lap
    """

    def __init__(
        self,
        event_queue: asyncio.Queue[LapEvent],
        output_queue: asyncio.Queue[CoachingCue],
    ) -> None:
        self._events = event_queue
        self._output = output_queue
        self._reference: ReferenceLap | None = None

        # Step 1 — zone-keyed buffer (brake/approaching events only)
        self._buffer: list[LapEvent] = []
        self._buffer_zone_id: int = -2  # -2 = empty sentinel

        # Step 5 — cooldown: zones that already fired a cue this lap
        self._fired_this_lap: dict[int, str] = {}  # zone_id → event_type emitted

        # Step 3 — consistency: previous-lap event type per zone
        self._zone_last_event_type: dict[int, str] = {}

        # Throttle: distance-based cooldown (not zone-based)
        self._throttle_last_distance: dict[str, float] = {}

        # Corner labels: auto-numbered (T1, T2…) or loaded from a track override file
        self._corner_labels: list[str] = []

    def set_reference(self, reference: ReferenceLap | None) -> None:
        self._reference = reference
        self._corner_labels = self._load_corner_labels(reference)

    @staticmethod
    def _load_corner_labels(reference: ReferenceLap | None) -> list[str]:
        """
        Load corner name overrides for this track from data/track_corners/{track_id}.json.
        Format: a JSON array of strings, one per braking zone in lap-distance order.
        Falls back to auto-numbering (T1, T2…) when the file is absent or incomplete.
        """
        if reference is None:
            return []
        path = os.path.join(_CORNER_DIR, f"{reference.lap.track_id}.json")
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                return [str(s) for s in data]
        except FileNotFoundError:
            pass
        except Exception:
            log.warning("Failed to load corner labels from %s", path)
        return []

    def _corner_label(self, zone_id: int) -> str:
        """Return the display label for a zone: override name or 'T{n}'."""
        if 0 <= zone_id < len(self._corner_labels):
            return self._corner_labels[zone_id]
        return f"T{zone_id + 1}"

    def reset_lap(self) -> None:
        """Call at the start of each new lap."""
        # Carry forward this lap's event types as consistency history
        self._zone_last_event_type = dict(self._fired_this_lap)
        self._fired_this_lap = {}
        self._throttle_last_distance.clear()
        self._buffer.clear()
        self._buffer_zone_id = -2

    # ── Async loop ────────────────────────────────────────────────────────────

    async def run(self) -> None:
        while True:
            try:
                event = await asyncio.wait_for(self._events.get(), timeout=_FLUSH_TIMEOUT)
                self._events.task_done()
                self._on_event(event)
            except TimeoutError:
                self._flush()

    # ── Step 1: Group ────────────────────────────────────────────────────────

    def _on_event(self, event: LapEvent) -> None:
        if _EVENT_PRIORITY.get(event.event_type) is None:
            return

        if event.event_type in _THROTTLE_EVENTS:
            # Throttle events are not corner-specific — apply cooldown directly
            cue = self._throttle_cue(event)
            if cue is not None:
                self._emit(cue)
            return

        # Brake / approaching: group by zone_id
        zone_id = self._find_zone_id(event)

        if self._buffer_zone_id == -2:
            # Buffer is empty — start a new group
            self._buffer_zone_id = zone_id
            self._buffer.append(event)
        elif zone_id == self._buffer_zone_id:
            self._buffer.append(event)
        else:
            # Different zone → flush current group, start fresh
            self._flush()
            self._buffer_zone_id = zone_id
            self._buffer.append(event)

    def _find_zone_id(self, event: LapEvent) -> int:
        if event.event_type == "APPROACHING_ZONE":
            return int(event.delta_vs_reference) if event.delta_vs_reference is not None else -1
        if self._reference is not None and self._reference.braking_zones:
            result = self._reference.nearest_zone_for_distance(event.lap_distance)
            if result is not None:
                return result[0]
        return -1

    def _flush(self) -> None:
        if not self._buffer:
            self._buffer_zone_id = -2
            return
        events, zone_id = self._buffer, self._buffer_zone_id
        self._buffer = []
        self._buffer_zone_id = -2
        cue = self._select(events, zone_id)
        if cue is not None:
            self._fired_this_lap[zone_id] = cue.event_type
            self._emit(cue)

    # ── Step 2: Conflict resolution ───────────────────────────────────────────

    @staticmethod
    def _resolve_conflicts(events: list[LapEvent]) -> list[LapEvent]:
        """Remove contradictory BRAKE_EARLY / BRAKE_LATE pairs."""
        early = [e for e in events if e.event_type == "BRAKE_EARLY"]
        late = [e for e in events if e.event_type == "BRAKE_LATE"]
        other = [e for e in events if e.event_type not in ("BRAKE_EARLY", "BRAKE_LATE")]

        if not (early and late):
            return events  # no conflict

        best_early = max(early, key=lambda e: abs(e.delta_vs_reference or 0))
        best_late = max(late, key=lambda e: abs(e.delta_vs_reference or 0))
        d_early = abs(best_early.delta_vs_reference or 0)
        d_late = abs(best_late.delta_vs_reference or 0)

        if abs(d_early - d_late) < 10.0:
            # Too close to call — driver is inconsistent, discard both
            log.debug("Conflicting BRAKE_EARLY/LATE within 10m delta — discarding both")
            return other

        winner = best_early if d_early > d_late else best_late
        return [winner] + other

    # ── Steps 3 & 4: Score and select ────────────────────────────────────────

    def _select(self, events: list[LapEvent], zone_id: int) -> CoachingCue | None:
        if zone_id != -2 and zone_id in self._fired_this_lap:
            return None  # Already gave feedback for this corner this lap

        resolved = self._resolve_conflicts(events)
        if not resolved:
            return None

        best = max(resolved, key=lambda e: self._score(e, zone_id))
        return self._build_cue(best, zone_id)

    def _score(self, event: LapEvent, zone_id: int) -> float:
        severity = _SEVERITY_SCORE.get(event.severity, 0.0)
        delta = abs(event.delta_vs_reference or 0.0)
        if event.event_type == "BRAKE_LIGHT":
            delta *= 100.0
        priority_bonus = (5 - _EVENT_PRIORITY.get(event.event_type, 5)) * 2.0
        consistency_bonus = (
            _CONSISTENCY_BONUS
            if zone_id != -1 and self._zone_last_event_type.get(zone_id) == event.event_type
            else 0.0
        )
        return severity + delta + priority_bonus + consistency_bonus

    # ── Step 5: Emit ─────────────────────────────────────────────────────────

    def _build_cue(self, event: LapEvent, zone_id: int) -> CoachingCue:
        priority = _EVENT_PRIORITY.get(event.event_type, 5)
        if event.event_type == "APPROACHING_ZONE":
            label = self._corner_label(zone_id) if zone_id >= 0 else ""
            body = _format_message(
                # Derive reactive event type from the pre-built message text isn't
                # reliable — use the stored history instead.
                event.event_type,
                event.delta_vs_reference,
                event.message,
            )
            # Use the raw message from AnalysisEngine (e.g. "Brake earlier ahead")
            # but strip the "ahead" suffix — the UPCOMING prefix makes it redundant.
            raw = event.message.replace(" ahead", "").strip()
            message = f"UPCOMING ({label}): → {raw}" if label else f"UPCOMING: → {raw}"
        else:
            body = _format_message(event.event_type, event.delta_vs_reference, event.message)
            message = f"{self._corner_label(zone_id)}: {body}" if zone_id >= 0 else body
        return CoachingCue(
            message=message,
            priority=priority,
            zone_id=zone_id,
            lap_distance=event.lap_distance,
            event_type=event.event_type,
        )

    def _throttle_cue(self, event: LapEvent) -> CoachingCue | None:
        last = self._throttle_last_distance.get(event.event_type, -cfg.feedback_cooldown_m - 1)
        if event.lap_distance - last < cfg.feedback_cooldown_m:
            return None
        self._throttle_last_distance[event.event_type] = event.lap_distance
        return CoachingCue(
            message=_format_message(event.event_type, event.delta_vs_reference, event.message),
            priority=_EVENT_PRIORITY.get(event.event_type, 5),
            zone_id=-1,
            lap_distance=event.lap_distance,
            event_type=event.event_type,
        )

    def _emit(self, cue: CoachingCue) -> None:
        with contextlib.suppress(asyncio.QueueFull):
            self._output.put_nowait(cue)
