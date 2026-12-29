"""Furniture operands must not be decoded as commands in room inspection."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import mine_room_scd

class ObjectDecodeTests(unittest.TestCase):
    def test_room002_cabinet_records_preserve_following_flag_command(self):
        # ROOM4060 init records, offsets0x24fa8 and0x24fc4. Several operand
        # bytes resemble valid commands; the old4-byte width desynchronised.
        objects = bytes.fromhex(
            '1f 00 11 ff c4 27 00 00 0a 23 00 04 00 00 5e 01 00 00 a2 fe c8 00 4c 04 b0 04 58 02 '
            '1f 01 11 ff c0 27 00 00 ec 27 00 04 00 00 2c 01 00 00 d4 fe c8 00 4c 04 b0 04 58 02')
        data = objects + bytes.fromhex('05 00 45 00 00')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            end = mine_room_scd.decode(data, 0, len(data), 'cabinet fixture')
        lines = out.getvalue().splitlines()[1:]
        self.assertEqual(end, len(data))
        self.assertEqual(len(lines), 4)
        self.assertIn('0x0000: 1F omodel_set', lines[0])
        self.assertIn('0x001c: 1F omodel_set', lines[1])
        self.assertIn('0x0038: 05 bit_op', lines[2])
        self.assertIn('set', lines[2])
        self.assertIn('0x003c: 00 block_end', lines[3])

if __name__ == '__main__':
    unittest.main()
