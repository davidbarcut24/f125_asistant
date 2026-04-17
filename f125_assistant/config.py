"""Central configuration for the F1 telemetry coaching assistant."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Config:
    # Network
    udp_host: str = "0.0.0.0"
    udp_port: int = 20777

    # Game version: 23 or 25
    game_year: int = 23

    # Pipeline queue sizes
    raw_queue_size: int = 128
    parsed_queue_size: int = 128
    event_queue_size: int = 64

    # Analysis thresholds
    brake_early_threshold_m: float = 15.0  # metres before reference brake point
    brake_late_threshold_m: float = 15.0  # metres after reference brake point
    brake_light_threshold: float = 0.20  # peak brake delta vs reference
    throttle_lift_threshold: float = 0.85  # player throttle below this on a long straight
    throttle_lift_straight_min_m: float = 200.0  # minimum straight length to flag lift
    throttle_slow_pickup_m: float = 30.0  # metres to reach full throttle vs reference
    throttle_partial_threshold: float = 0.95  # reference full throttle
    throttle_partial_player_max: float = 0.95  # player considered partial below this
    throttle_partial_min_m: float = 50.0  # minimum distance for partial flag

    # Feedback
    feedback_cooldown_m: float = 100.0  # metres between same-type throttle messages
    ring_buffer_size: int = 7  # samples for smoothing

    # Predictive lookahead
    lookahead_m: float = 150.0  # metres ahead to scan for upcoming braking zones
    predictive_offset_m: float = 100.0  # emit predictive cue this far before zone start

    # Distance bucketing for reference lap (metres per bucket)
    reference_bucket_m: int = 5

    # Storage
    reference_dir: str = "data/references"

    # Display
    show_telemetry_header: bool = True
    telemetry_update_hz: float = 10.0  # max terminal refresh rate

    # GUI (Dear PyGui)
    gui_width: int = 1200
    gui_height: int = 700
    gui_port: int = 8125  # unused by DPG, kept for future WebSocket mode


# Global singleton
cfg = Config()
