"""Original PC backgrounds and standard TIMs must retain every pixel."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import pak_view


def direct_tim(words, *, pc=False):
    payload = struct.pack('<' + 'H' * len(words), *words)
    size = len(payload) + (0 if pc else 12)
    return struct.pack('<IIIhhHH', 0x10, 2, size, 0, 0, len(words), 1) + payload


class TimImageLengthTests(unittest.TestCase):
    def test_pc_payload_length_keeps_tail_pixels_and_next_image(self):
        words = [0x001f, 0x03e0, 0x7c00, 0x7fff, 0, 0x4210, 0x1234]
        first = direct_tim(words, pc=True)
        stream = b'prefix!!' + first + direct_tim([0x001f])
        pixels, width, height, _, end = pak_view.parse_tim(stream, 8)
        self.assertEqual((width, height, end), (len(words), 1, 8 + len(first)))
        self.assertEqual(pixels, [pak_view.rgb555(x)[:3] for x in words])
        self.assertEqual(pak_view.parse_tim(stream, end)[0], [(255, 0, 0)])

    def test_standard_header_inclusive_length_and_stream_scan(self):
        first = direct_tim([0x001f, 0x03e0, 0x7c00])
        second = direct_tim([0x7fff], pc=True)
        pixels, width, height, _, end = pak_view.parse_tim(first + second, 0)
        self.assertEqual(pixels, [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        self.assertEqual((width, height, end), (3, 1, len(first)))
        self.assertEqual(pak_view.find_tims(first + second), [0, len(first)])

    def test_truncated_pc_payload_warns_instead_of_fabricating_tail(self):
        warnings = []
        stream = direct_tim([0x001f] * 8, pc=True)[:-2]
        pixels, _, _, _, end = pak_view.parse_tim(stream, 0, warnings.append)
        self.assertEqual(len(pixels), 7)
        self.assertEqual(end, len(stream) + 2)
        self.assertEqual(warnings, ['truncated image block: expected 8x1, got 7 px'])

    def test_standard_indexed_tim_keeps_clut_and_word_width(self):
        clut = struct.pack('<IhhHHHH', 16, 0, 0, 2, 1, 0x001f, 0x7c00)
        image = struct.pack('<IhhHH', 14, 0, 0, 1, 1) + bytes([0, 1])
        stream = struct.pack('<II', 0x10, 9) + clut + image
        pixels, width, height, _, end = pak_view.parse_tim(stream, 0)
        self.assertEqual(pixels, [(255, 0, 0), (0, 0, 255)])
        self.assertEqual((width, height, end), (2, 1, len(stream)))

    def test_invalid_header_inclusive_length_is_rejected(self):
        stream = bytearray(direct_tim([0x001f]))
        struct.pack_into('<I', stream, 8, 4)
        with self.assertRaisesRegex(ValueError, 'invalid TIM image block length'):
            pak_view.parse_tim(stream, 0)


if __name__ == '__main__':
    unittest.main()
