"""Entry point: python -m f125_assistant"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging

from f125_assistant.analysis.comparator import LapDelta
from f125_assistant.analysis.engine import AnalysisEngine
from f125_assistant.config import cfg
from f125_assistant.feedback.console import ConsolePresenter
from f125_assistant.feedback.engine import FeedbackEngine
from f125_assistant.feedback.presenter import Presenter
from f125_assistant.models.events import CoachingCue, LapEvent
from f125_assistant.models.lap import Lap, ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample
from f125_assistant.net.listener import listen_udp
from f125_assistant.packets.codec import decode_packet
from f125_assistant.session.manager import SessionManager
from f125_assistant.storage.reference import load_reference, save_reference

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.FileHandler("f125_assistant.log", encoding="utf-8")],
)
log = logging.getLogger(__name__)


async def decode_worker(
    raw_queue: asyncio.Queue[bytes],
    parsed_queue: asyncio.Queue[object],
) -> None:
    """Decode raw UDP bytes into typed packets."""
    while True:
        data = await raw_queue.get()
        try:
            packet = decode_packet(data, cfg.game_year)
            if packet is not None:
                if parsed_queue.full():
                    with contextlib.suppress(asyncio.QueueEmpty):
                        parsed_queue.get_nowait()
                with contextlib.suppress(asyncio.QueueFull):
                    parsed_queue.put_nowait(packet)
        except Exception:
            log.exception("decode_worker error")
        finally:
            raw_queue.task_done()


async def lap_store_worker(
    lap_queue: asyncio.Queue[Lap],
    analysis_engine: AnalysisEngine,
    feedback_engine: FeedbackEngine,
    presenter: Presenter,
    current_track: list[int],  # mutable box for track_id
) -> None:
    """Handle completed laps: persist best reference, update analysis engine."""
    best_time_ms: dict[int, int] = {}
    reference_per_track: dict[int, ReferenceLap] = {}

    while True:
        lap: Lap = await lap_queue.get()
        try:
            track_id = lap.track_id

            # Load reference if not yet loaded for this track
            if track_id not in reference_per_track:
                ref = await load_reference(track_id, cfg.reference_dir)
                if ref is not None:
                    reference_per_track[track_id] = ref
                    best_time_ms[track_id] = ref.lap.lap_time_ms
                    analysis_engine.set_reference(ref)
                    feedback_engine.set_reference(ref)
                    presenter.set_reference_info(ref.lap.lap_time_ms)
                    log.info("Loaded reference lap for track %d", track_id)
                else:
                    presenter.set_recording_reference()

            # Reset per-lap cooldowns for the new lap
            feedback_engine.reset_lap()
            analysis_engine.reset_lap()

            is_best = False
            if lap.is_valid and not lap.is_pit_lap:
                prev_best = best_time_ms.get(track_id, 2**31)
                if lap.lap_time_ms > 0 and lap.lap_time_ms < prev_best:
                    is_best = True
                    best_time_ms[track_id] = lap.lap_time_ms
                    ref = ReferenceLap.from_lap(lap, cfg.reference_bucket_m)
                    reference_per_track[track_id] = ref
                    analysis_engine.set_reference(ref)
                    feedback_engine.set_reference(ref)
                    presenter.set_reference_info(lap.lap_time_ms)
                    await save_reference(lap, cfg.reference_dir)
                    log.info(
                        "New best lap for track %d: %.3fs (%d braking zones)",
                        track_id,
                        lap.lap_time_ms / 1000,
                        len(ref.braking_zones),
                    )

            presenter.on_lap_completed(lap.is_valid)
            presenter.on_lap_stored(lap, is_best)
        except Exception:
            log.exception("lap_store_worker error")
        finally:
            lap_queue.task_done()


async def main(gui: bool = False) -> None:
    log.info("Starting F1 Telemetry Coach (game year: F1 %d)", cfg.game_year)

    # Queues
    raw_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=cfg.raw_queue_size)
    parsed_queue: asyncio.Queue[object] = asyncio.Queue(maxsize=cfg.parsed_queue_size)
    sample_queue: asyncio.Queue[TelemetrySample] = asyncio.Queue(maxsize=256)
    lap_queue: asyncio.Queue[Lap] = asyncio.Queue(maxsize=32)
    event_queue: asyncio.Queue[LapEvent] = asyncio.Queue(maxsize=cfg.event_queue_size)
    delta_queue: asyncio.Queue[LapDelta] = asyncio.Queue(maxsize=64)
    feedback_queue: asyncio.Queue[CoachingCue] = asyncio.Queue(maxsize=cfg.event_queue_size)

    # Display queue (separate from analysis sample_queue)
    display_sample_queue: asyncio.Queue[TelemetrySample] = asyncio.Queue(maxsize=32)

    # Components
    session_mgr = SessionManager(
        in_queue=parsed_queue,
        sample_queue=sample_queue,
        lap_queue=lap_queue,
    )
    analysis_eng = AnalysisEngine(
        sample_queue=sample_queue,
        event_queue=event_queue,
        delta_queue=delta_queue,
    )
    feedback_eng = FeedbackEngine(
        event_queue=event_queue,
        output_queue=feedback_queue,
    )

    # Select presenter based on --gui flag
    presenter: Presenter
    if gui:
        from f125_assistant.gui.presenter import GuiPresenter

        presenter = GuiPresenter(
            sample_queue=display_sample_queue,
            delta_queue=delta_queue,
            feedback_queue=feedback_queue,
        )
        log.info("GUI mode: dashboard at http://localhost:%d (close window to exit)", cfg.gui_port)
    else:
        presenter = ConsolePresenter(
            sample_queue=display_sample_queue,
            delta_queue=delta_queue,
            feedback_queue=feedback_queue,
        )

    # Re-wire: session manager writes to unified_sample_queue for fan-out
    unified_sample_queue: asyncio.Queue[TelemetrySample] = asyncio.Queue(maxsize=256)
    session_mgr._samples = unified_sample_queue

    async def fan_out_samples() -> None:
        """Read from unified_sample_queue, write to analysis + display queues."""
        while True:
            sample = await unified_sample_queue.get()
            try:
                if not sample_queue.full():
                    sample_queue.put_nowait(sample)
                if display_sample_queue.full():
                    with contextlib.suppress(asyncio.QueueEmpty):
                        display_sample_queue.get_nowait()
                display_sample_queue.put_nowait(sample)
            except asyncio.QueueFull:
                pass
            finally:
                unified_sample_queue.task_done()

    current_track: list[int] = [-1]

    tasks = [
        asyncio.create_task(
            listen_udp(cfg.udp_host, cfg.udp_port, raw_queue), name="udp-listener"
        ),
        asyncio.create_task(decode_worker(raw_queue, parsed_queue), name="decode-worker"),
        asyncio.create_task(session_mgr.run(), name="session-manager"),
        asyncio.create_task(fan_out_samples(), name="fan-out"),
        asyncio.create_task(analysis_eng.run(), name="analysis-engine"),
        asyncio.create_task(feedback_eng.run(), name="feedback-engine"),
        asyncio.create_task(
            lap_store_worker(lap_queue, analysis_eng, feedback_eng, presenter, current_track),
            name="lap-store",
        ),
        asyncio.create_task(presenter.run(), name="presenter"),
    ]

    log.info("All tasks started. Listening on %s:%d", cfg.udp_host, cfg.udp_port)

    try:
        await asyncio.gather(*tasks)
    except (KeyboardInterrupt, asyncio.CancelledError):
        log.info("Shutting down...")
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        log.info("Shutdown complete.")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="F1 Telemetry Coach — real-time coaching from live UDP telemetry"
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the Dear PyGui dashboard instead of the terminal UI",
    )
    return parser.parse_args()


def main_cli() -> None:
    args = _parse_args()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main(gui=args.gui))


if __name__ == "__main__":
    main_cli()
