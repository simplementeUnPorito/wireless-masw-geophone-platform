"""Fixed-counter integration contracts and arithmetic boundary checks.

These checks complement Creator synthesis/place/route/STA; they are not an
RTL simulator. The timing calculation assumes the nominal 1 kHz clock.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parents[1]
RTL = (ROOT / 'superMaquina/superMaquina.v').read_text()
MAIN = (ROOT / 'main.c').read_text()
CAL = (ROOT / 'calibration.c').read_text()
ADC = (ROOT / 'psoc_adc.c').read_text()


class FixedWarmupTests(unittest.TestCase):
    def test_80ms_period_and_nominal_clock_phase_bound(self):
        period = int(re.search(r'#define FIR_WARMUP_COUNTER_PERIOD (\d+)u', MAIN)[1])
        self.assertEqual(period, 80)
        # FF TC is asserted one clock after the counter reaches zero.
        for first_tick_ms in (0.001, 0.25, 0.5, 0.999):
            elapsed_ms = period + first_tick_ms
            self.assertGreaterEqual(elapsed_ms, 80)
            self.assertLess(elapsed_ms, 81)
        self.assertIn('counter_WritePeriod(FIR_WARMUP_COUNTER_PERIOD)', MAIN)

    def test_reset_held_until_real_conversion_and_stale_tc_cleared(self):
        self.assertIn('assign reset_cnt         = reset || !warmup_started_reg;', RTL)
        self.assertIn('eoc_adc && !timer_event_sync_reg[2]', RTL)
        self.assertIn('state_reg != ST_ARMED || arm_pulse', RTL)
        self.assertIn('capture_filter_path && warmup_started_reg && timer_event_sync_reg[2]', RTL)
        self.assertNotRegex(RTL, r'output\s+up_cnt\b')
        self.assertNotRegex(MAIN, r'counter_(Start|Stop|WriteCounter)\s*\(')

    def test_tc2_synchronized_and_excluded_from_auxiliary_timer_irqs(self):
        self.assertIn("{tc_3, tc_2, tc_1, tc_0}", RTL)
        self.assertIn('timer_event_sync_reg <= timer_event_meta_reg', RTL)
        self.assertIn("~timer_event_live_d & 4'b1011", RTL)

    def test_all_512_batch_targets_close_on_exact_sample_count(self):
        self.assertIn("batch_will_finish_capture = (batch_count_reg == 9'd0)", RTL)
        self.assertIn("batch_count_reg <= batch_count_reg - 9'd1", RTL)
        self.assertNotIn('batch_limit_reg', RTL)
        for batches in range(1, 513):
            remaining, samples_left, consumed = batches - 1, 29, 0
            while True:
                consumed += 1
                if samples_left == 0:
                    done = remaining == 0
                    remaining = (remaining - 1) & 511
                    samples_left = 29
                    if done:
                        break
                else:
                    samples_left -= 1
            self.assertEqual(consumed, 30 * batches)

    def test_loaded_target_survives_idle_clear_and_arm(self):
        counter_block = re.search(
            r'always @\(posedge clk or posedge reset\)\s*begin\s*'
            r'if \(reset\)\s*batch_count_reg.*?\nend', RTL, re.S)[0]
        self.assertIn('batch_count_reg[7:0] <= cfg', counter_block)
        self.assertIn('batch_count_reg[8] <= cfg[0]', counter_block)
        for command in ('clear_flags_pulse', 'arm_pulse', '!ctrl_engine_en'):
            self.assertNotIn(command, counter_block)

    def test_sampling_uses_soc_without_software_conversion_triggers(self):
        for source in (MAIN, CAL, ADC):
            self.assertNotRegex(source, r'\bADC_StartConvert\s*\(')
            self.assertNotRegex(source, r'\bADC_Stop\s*\(')
        self.assertNotRegex(MAIN, r'\bADC_StopConvert\s*\(')
        self.assertIn('assign SOC_adc           = sync_det && soc_gate_open', RTL)
        # Keep the generated 18-bit Single Sample completion ISR untouched.
        generated = (ROOT / 'Generated_Source/PSoC5/ADC_INT.c').read_text()
        self.assertIn('ADC_StopConvert();', generated)

    def test_init_once_and_pause_without_power_gating(self):
        self.assertEqual(len(re.findall(r'\bADC_Start\s*\(', MAIN)), 1)
        self.assertNotRegex(CAL + ADC, r'\bADC_Start\s*\(')
        self.assertIn('if (ADC_Config != cfg)', ADC)
        for timer in ('Timer', 'Timer_1', 'Timer_3'):
            self.assertNotRegex(MAIN, rf'\b{timer}_(?:Start|Stop)\s*\(')
            body = re.search(rf'static void {timer}_Disable\(void\)\s*\{{([^}}]+)', MAIN)[1]
            self.assertIn(f'{timer}_CONTROL', body)
            self.assertNotIn('GLOBAL', body)


if __name__ == '__main__':
    unittest.main()
