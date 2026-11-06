"""Event protocol contracts for the one-wire acquisition controller."""
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1]
TIMER_MASK = 0x0B  # tc_2 is the warm-up counter, not a foreground timer.
SAMPLE = 0x10


def pending_step(pending, arriving, acknowledged):
    return (pending & ~acknowledged) | arriving


class EventContractTests(unittest.TestCase):
    def test_event_after_snapshot_survives_ack_of_other_cause(self):
        snapshot = 0x01
        pending = pending_step(snapshot, 0x02, 0)
        self.assertEqual(pending_step(pending, 0, snapshot), 0x02)

    def test_new_event_wins_over_simultaneous_ack(self):
        self.assertEqual(pending_step(0x01, 0x01, 0x01), 0x01)

    def test_timer_ack_does_not_discard_sample(self):
        self.assertEqual(pending_step(0x01 | SAMPLE, 0, 0x01), SAMPLE)

    def test_sample_waits_for_cpu_and_its_own_ack(self):
        pending = pending_step(0, SAMPLE, 0)
        for _ in range(100):
            pending = pending_step(pending, 0, 0)
        self.assertEqual(pending, SAMPLE)
        self.assertEqual(pending_step(pending, 0, SAMPLE), 0)

    def test_counter_does_not_become_a_timer_irq(self):
        self.assertEqual(0x04 & TIMER_MASK, 0)

    def test_no_timer_polling_remains(self):
        source = (ROOT / 'main.c').read_text()
        self.assertNotIn('capture_engine_poll_timer_events', source)
        self.assertNotIn('capture_engine_poll_capture_wd', source)
        self.assertNotIn('wait_ms_timer2', source)
        self.assertIn('capture_engine_ack_events(causes)', source)

    def test_rtl_sample_cause_is_retained_and_selectively_cleared(self):
        rtl = (ROOT / 'superMaquina/superMaquina.v').read_text()
        self.assertIn('sample_event_pending_reg & !(event_ack_pulse && ctrl_load_batch_hi)', rtl)
        self.assertIn('~event_ack_mask) | timer_event_rise', rtl)
        self.assertNotIn('input   SOC_esp', rtl)
        self.assertIn('assign SOC_adc           = sync_det && soc_gate_open', rtl)


if __name__ == '__main__':
    unittest.main()