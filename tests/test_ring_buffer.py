"""Unit tests for RingBuffer."""

from __future__ import annotations

import pytest

from f125_assistant.utils.ring_buffer import RingBuffer


def test_empty_mean_returns_zero() -> None:
    buf = RingBuffer(5)
    assert buf.mean() == 0.0


def test_single_push() -> None:
    buf = RingBuffer(5)
    buf.push(42.0)
    assert buf.mean() == pytest.approx(42.0)


def test_mean_of_multiple_values() -> None:
    buf = RingBuffer(4)
    for v in [10.0, 20.0, 30.0, 40.0]:
        buf.push(v)
    assert buf.mean() == pytest.approx(25.0)


def test_oldest_value_evicted_when_full() -> None:
    buf = RingBuffer(3)
    for v in [1.0, 2.0, 3.0]:
        buf.push(v)
    buf.push(10.0)  # evicts 1.0
    # Remaining: 2.0, 3.0, 10.0 → mean = 5.0
    assert buf.mean() == pytest.approx(5.0)


def test_size_one_always_returns_last_value() -> None:
    buf = RingBuffer(1)
    buf.push(99.0)
    buf.push(42.0)
    assert buf.mean() == pytest.approx(42.0)


def test_partial_fill_averages_pushed_values_only() -> None:
    buf = RingBuffer(10)
    buf.push(5.0)
    buf.push(15.0)
    assert buf.mean() == pytest.approx(10.0)


def test_full_property() -> None:
    buf = RingBuffer(3)
    assert not buf.full
    buf.push(1.0)
    buf.push(2.0)
    assert not buf.full
    buf.push(3.0)
    assert buf.full
