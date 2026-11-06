"""Guard the USB immediate-start path used by physical noise measurements."""
from pathlib import Path
import re
import unittest

SOURCE = (Path(__file__).parents[1] / 'Nodo comunicación/slaveS3/src/main.cpp').read_text()
BODY = re.search(r'static void requestStartNowFromUsb\(uint16_t n\)\n\{(.*?)\n\}',
                 SOURCE, re.S)[1]


class UsbSocStartTests(unittest.TestCase):
    def test_immediate_start_uses_allocation_without_requiring_armed_ack(self):
        active = re.search(r'g_start_store_active\s*=\s*([^;]+)', BODY)[1]
        self.assertIn('storeAllocated()', active)
        self.assertNotIn('storeReadyForHotWait()', active)

    def test_soc_pulses_resume_after_uart_start_command(self):
        self.assertLess(BODY.index('psocSyncWrite(LOW)'), BODY.index('psoc.startNow()'))
        self.assertIn('psocSyncWrite(HIGH)', BODY)
        self.assertLess(BODY.index('psoc.startNow()'), BODY.index('psocSyncWrite(HIGH)'))


if __name__ == '__main__':
    unittest.main()
