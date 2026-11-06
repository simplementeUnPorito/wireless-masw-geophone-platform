"""Check actual RTL command decoding: timer ACK must not act as ARM/START."""
from pathlib import Path
import re
import unittest

RTL = (Path(__file__).parents[1] / "superMaquina/superMaquina.v").read_text()


def decode(name, command):
    expression = re.search(r"wire\s+" + name + r"\s*=\s*(.*?);", RTL, re.S).group(1)
    expression = expression.replace("&&", " and ").replace("&", " and ")
    expression = expression.replace("||", " or ").replace("|", " or ")
    expression = expression.replace("!", " not ").replace("~", " not ")
    variables = {
        "ctrl_arm": bool(command & 1), "ctrl_start_now": bool(command & 2),
        "ctrl_stop": bool(command & 4), "ctrl_clear_flags": bool(command & 8),
        "ctrl_load_batch_lo": bool(command & 32),
        "ctrl_load_batch_hi": bool(command & 128),
        "ctrl_arm_d": False, "ctrl_start_now_d": False, "ctrl_stop_d": False,
        "ctrl_clear_flags_d": False, "ctrl_load_batch_lo_d": False,
        "ctrl_load_batch_hi_d": False, "event_ack_d": False,
        "event_ack_level": bool(command & 8 and command & 4),
    }
    return bool(eval(" ".join(expression.split()), {"__builtins__": {}}, variables))


class AckDecodeTests(unittest.TestCase):
    def test_ack_cannot_trigger_normal_state_commands(self):
        for command in (0x0D, 0x0E, 0x2C, 0x8C):
            for action in ("arm_pulse", "start_now_pulse", "stop_pulse",
                           "clear_flags_pulse", "load_batch_lo_pulse",
                           "load_batch_hi_pulse"):
                with self.subTest(command=hex(command), action=action):
                    self.assertFalse(decode(action, command))

    def test_normal_commands_still_work(self):
        for command, action in ((1, "arm_pulse"), (2, "start_now_pulse"),
                                (4, "stop_pulse"), (8, "clear_flags_pulse"),
                                (32, "load_batch_lo_pulse"),
                                (128, "load_batch_hi_pulse")):
            with self.subTest(action=action):
                self.assertTrue(decode(action, command))


if __name__ == "__main__":
    unittest.main()
