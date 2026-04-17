"""AsyncUDPListener — receives raw UDP datagrams and pushes bytes to a queue."""

from __future__ import annotations

import asyncio
import contextlib
import logging

log = logging.getLogger(__name__)

MAX_UDP_PACKET = 4096


class _UDPProtocol(asyncio.DatagramProtocol):
    def __init__(self, queue: asyncio.Queue[bytes]) -> None:
        self._queue = queue

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if self._queue.full():
            # Drop oldest to maintain backpressure
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
        with contextlib.suppress(asyncio.QueueFull):
            self._queue.put_nowait(data)

    def error_received(self, exc: Exception) -> None:
        log.warning("UDP error: %s", exc)


async def listen_udp(
    host: str,
    port: int,
    queue: asyncio.Queue[bytes],
) -> None:
    """Bind UDP socket and push datagrams to *queue* until cancelled."""
    loop = asyncio.get_running_loop()
    log.info("Binding UDP listener on %s:%d", host, port)
    transport, _ = await loop.create_datagram_endpoint(
        lambda: _UDPProtocol(queue),
        local_addr=(host, port),
    )
    try:
        await asyncio.get_event_loop().create_future()  # run forever
    except asyncio.CancelledError:
        pass
    finally:
        transport.close()
        log.info("UDP listener closed")
