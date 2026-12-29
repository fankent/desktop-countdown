"""Unit tests for the pure countdown logic (run: python -m unittest discover -s tests)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from countdown_bar.core import (  # noqa: E402
    GREEN,
    RED,
    YELLOW,
    CountdownTimer,
    TimerState,
    describe_duration,
    format_clock,
    hms_to_seconds,
    progress_color,
    rgb_hex,
    seconds_to_hms,
)


class FakeClock:
    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class ColorTests(unittest.TestCase):
    def test_endpoints_and_midpoint(self) -> None:
        self.assertEqual(progress_color(0.0), GREEN)
        self.assertEqual(progress_color(0.5), YELLOW)
        self.assertEqual(progress_color(1.0), RED)

    def test_quarter_points(self) -> None:
        self.assertEqual(progress_color(0.25), (150, 212, 87))
        self.assertEqual(progress_color(0.75), (255, 144, 69))

    def test_clamped_outside_range(self) -> None:
        self.assertEqual(progress_color(-2.0), GREEN)
        self.assertEqual(progress_color(9.0), RED)

    def test_hex(self) -> None:
        self.assertEqual(rgb_hex(GREEN), "#2ED573")
        self.assertEqual(rgb_hex(YELLOW), "#FFD43B")
        self.assertEqual(rgb_hex(RED), "#FF4D4F")

    def test_transitions_are_gradual(self) -> None:
        # Red rises across the whole range; after the midpoint green falls and
        # before the midpoint blue falls.
        reds = [progress_color(step / 100)[0] for step in range(101)]
        self.assertEqual(reds, sorted(reds))
        greens = [progress_color(step / 100)[1] for step in range(50, 101)]
        self.assertEqual(greens, sorted(greens, reverse=True))
        blues = [progress_color(step / 100)[2] for step in range(0, 51)]
        self.assertEqual(blues, sorted(blues, reverse=True))
        self.assertGreater(progress_color(0.6)[1], progress_color(0.9)[1])


class FormatTests(unittest.TestCase):
    def test_clock_formats(self) -> None:
        self.assertEqual(format_clock(0), "00:00")
        self.assertEqual(format_clock(1), "00:01")
        self.assertEqual(format_clock(59.2), "01:00")
        self.assertEqual(format_clock(60), "01:00")
        self.assertEqual(format_clock(1500), "25:00")
        self.assertEqual(format_clock(3599), "59:59")
        self.assertEqual(format_clock(3600), "1:00:00")
        self.assertEqual(format_clock(3661), "1:01:01")
        self.assertEqual(format_clock(60, force_hours=True), "0:01:00")
        self.assertEqual(format_clock(-5), "00:00")
        self.assertEqual(format_clock(99 * 3600 + 59 * 60 + 59), "99:59:59")

    def test_describe_duration(self) -> None:
        self.assertEqual(describe_duration(0), "未设置")
        self.assertEqual(describe_duration(1), "1 秒")
        self.assertEqual(describe_duration(60), "1 分钟")
        self.assertEqual(describe_duration(90), "1 分钟 30 秒")
        self.assertEqual(describe_duration(3600), "1 小时")
        self.assertEqual(describe_duration(3660), "1 小时 1 分钟")
        self.assertEqual(describe_duration(3661), "1 小时 1 分钟 1 秒")

    def test_hms_round_trip(self) -> None:
        self.assertEqual(hms_to_seconds(1, 2, 3), 3723)
        self.assertEqual(seconds_to_hms(3723), (1, 2, 3))
        self.assertEqual(hms_to_seconds(150, 99, 99), 99 * 3600 + 59 * 60 + 59)

    def test_remaining_rounds_up(self) -> None:
        timer = CountdownTimer(FakeClock())
        timer.set_duration(10)
        timer.start()
        self.assertEqual(timer.snapshot().remaining_seconds, 10)
        # 0.2 s elapsed -> still displays 10; 1.0 s elapsed -> displays 9.
        timer._clock.advance(0.2)  # type: ignore[attr-defined]
        self.assertEqual(timer.snapshot().remaining_seconds, 10)
        timer._clock.advance(0.8)  # type: ignore[attr-defined]
        self.assertEqual(timer.snapshot().remaining_seconds, 9)


class TimerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.timer = CountdownTimer(self.clock)

    def test_full_lifecycle(self) -> None:
        self.timer.set_duration(10)
        idle = self.timer.snapshot()
        self.assertIs(idle.state, TimerState.IDLE)
        self.assertEqual(idle.remaining, 10)
        self.assertEqual(idle.remaining_ratio, 1.0)
        self.assertEqual(idle.elapsed_ratio, 0.0)

        self.assertTrue(self.timer.start())
        self.clock.advance(2.5)
        snap = self.timer.snapshot()
        self.assertIs(snap.state, TimerState.RUNNING)
        self.assertAlmostEqual(snap.remaining, 7.5)
        self.assertAlmostEqual(snap.elapsed_ratio, 0.25)
        self.assertAlmostEqual(snap.remaining_ratio, 0.75)
        self.assertEqual(snap.remaining_seconds, 8)

        self.assertTrue(self.timer.pause())
        self.assertIs(self.timer.state, TimerState.PAUSED)
        paused = self.timer.snapshot()
        self.assertAlmostEqual(paused.remaining, 7.5)

        # Time does not move while paused.
        self.clock.advance(30)
        self.assertIs(self.timer.snapshot().state, TimerState.PAUSED)
        self.assertAlmostEqual(self.timer.snapshot().remaining, 7.5)

        self.assertTrue(self.timer.resume())
        self.clock.advance(1.5)
        self.assertAlmostEqual(self.timer.snapshot().remaining, 6.0)

        self.clock.advance(6.0)
        done = self.timer.snapshot()
        self.assertIs(done.state, TimerState.FINISHED)
        self.assertEqual(done.remaining, 0.0)
        self.assertEqual(done.remaining_seconds, 0)
        self.assertEqual(done.elapsed_ratio, 1.0)
        self.assertEqual(done.remaining_ratio, 0.0)

    def test_no_ops_in_wrong_state(self) -> None:
        self.assertFalse(self.timer.start())  # no duration
        self.assertFalse(self.timer.pause())
        self.assertFalse(self.timer.resume())
        self.timer.set_duration(5)
        self.assertFalse(self.timer.resume())
        self.timer.start()
        self.assertFalse(self.timer.start())
        self.assertFalse(self.timer.resume())
        with self.assertRaises(RuntimeError):
            self.timer.set_duration(10)
        with self.assertRaises(RuntimeError):
            self.timer.clear()

    def test_duration_validation(self) -> None:
        with self.assertRaises(ValueError):
            self.timer.set_duration(0)
        with self.assertRaises(ValueError):
            self.timer.set_duration(-3)

    def test_reset_restores_original_duration(self) -> None:
        self.timer.set_duration(20)
        self.timer.start()
        self.clock.advance(7)
        self.timer.pause()
        self.timer.reset()
        snap = self.timer.snapshot()
        self.assertIs(snap.state, TimerState.IDLE)
        self.assertEqual(snap.remaining, 20)
        self.assertEqual(snap.total, 20)

    def test_restart_from_finished(self) -> None:
        self.timer.set_duration(3)
        self.timer.start()
        self.clock.advance(3.5)
        self.assertIs(self.timer.snapshot().state, TimerState.FINISHED)
        self.assertTrue(self.timer.start())
        snap = self.timer.snapshot()
        self.assertIs(snap.state, TimerState.RUNNING)
        self.assertEqual(snap.remaining, 3.0)

    def test_pause_at_exact_finish_promotes_to_finished(self) -> None:
        self.timer.set_duration(4)
        self.timer.start()
        self.clock.advance(4.0)
        self.assertTrue(self.timer.pause())
        self.assertIs(self.timer.state, TimerState.FINISHED)
        self.assertEqual(self.timer.snapshot().remaining, 0.0)

    def test_finish_boundary(self) -> None:
        self.timer.set_duration(5)
        self.timer.start()
        self.clock.advance(4.999)
        self.assertIs(self.timer.snapshot().state, TimerState.RUNNING)
        self.clock.advance(0.001)
        self.assertIs(self.timer.snapshot().state, TimerState.FINISHED)

    def test_reconfigure_after_finish(self) -> None:
        self.timer.set_duration(2)
        self.timer.start()
        self.clock.advance(2)
        self.assertIs(self.timer.snapshot().state, TimerState.FINISHED)
        self.timer.set_duration(30)
        snap = self.timer.snapshot()
        self.assertIs(snap.state, TimerState.IDLE)
        self.assertEqual(snap.remaining, 30)

    def test_clear(self) -> None:
        self.timer.set_duration(5)
        self.timer.clear()
        snap = self.timer.snapshot()
        self.assertIs(snap.state, TimerState.IDLE)
        self.assertEqual(snap.total, 0)
        self.assertEqual(snap.remaining_ratio, 0.0)
        self.assertFalse(self.timer.start())


if __name__ == "__main__":
    unittest.main()
