from io import BytesIO
import struct
import unittest

from marginmux.wire.contracts import HEADER, MAX_FRAME, NO_INDEX, Reject, Scan, Status, decode_reply
from marginmux.wire.service import FramingError, read_frame, write_frame
from tools.workload import encode


class ShortReader(BytesIO):
    def readinto(self, target):
        return super().readinto(target[:1])


class ShortWriter(BytesIO):
    def write(self, source):
        return super().write(source[:2])


class TestWire(unittest.TestCase):
    def test_one_byte_reads_keep_frame_and_empty_frame_distinct(self):
        # TRAP-55
        wire = ShortReader(b'\x03\0\0\0abc\0\0\0\0\x01\0\0\0z')
        self.assertEqual(read_frame(wire), b'abc')
        self.assertEqual(read_frame(wire), b'')
        self.assertEqual(read_frame(wire), b'z')
        self.assertIsNone(read_frame(wire))

    def test_partial_prefix_and_body_raise(self):
        # TRAP-58
        for raw in (b'\0', b'\x02\0\0\0a'):
            with self.subTest(raw=raw), self.assertRaisesRegex(FramingError, 'truncated'):
                read_frame(ShortReader(raw))

    def test_excessive_payload_rejected_before_reading(self):
        source = BytesIO(struct.pack('<I', MAX_FRAME + 1) + b'still here')
        with self.assertRaisesRegex(FramingError, '8 MiB'):
            read_frame(source)
        self.assertEqual(source.read(), b'still here')

    def test_short_writes_include_header_and_body(self):
        destination = ShortWriter()
        write_frame(destination, b'header', b'records')
        self.assertEqual(destination.getvalue(), b'\r\0\0\0headerrecords')

    def test_zero_progress_write_raises(self):
        class Blocked:
            def write(self, data):
                return 0

        with self.assertRaisesRegex(OSError, 'no progress'):
            write_frame(Blocked(), b'reply')

    def test_views_have_exact_logical_ranges(self):
        original = encode(17, [(8, 0, 1, 3)], [(1, 2, 2)], b'abcde')
        scan = Scan.decode(original[4:])
        self.assertEqual(scan.sequence, 17)
        self.assertEqual(scan.request_count, 1)
        self.assertEqual(scan.requests, struct.pack('<IIII', 8, 0, 1, 3))
        self.assertEqual(scan.spans, struct.pack('<IIi', 1, 2, 2))
        self.assertEqual(scan.arena, b'abcde')

    def test_unknown_flags_or_mismatched_sections_rejected(self):
        raw = [HEADER.pack(3, 0, 0, 0, 1), HEADER.pack(3, 0, 0, 0, 0) + b'x',
               HEADER.pack(3, 1, 0, 0, 0), HEADER.pack(3, 16385, 0, 0, 0),
               HEADER.pack(3, 0, 131073, 0, 0)]
        for frame in raw:
            with self.subTest(frame=frame), self.assertRaises(Reject) as raised:
                Scan.decode(frame)
            self.assertEqual(raised.exception.status, Status.FRAME)

    def test_reply_reader_rejects_records_on_error(self):
        header = struct.pack('<QII', 17, 2, NO_INDEX)
        self.assertEqual(decode_reply(header), (17, Status.SEQUENCE, NO_INDEX, []))
        with self.assertRaisesRegex(ValueError, 'size'):
            decode_reply(header + b'\0' * 28)

    def test_reply_reader_rejects_incomplete_or_unknown_reply(self):
        for raw in (b'\0' * 15, struct.pack('<QII', 0, 0, 1), struct.pack('<QII', 0, 99, 0)):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode_reply(raw)

    def test_golden_capture_matches_public_generator_and_layout(self):
        from pathlib import Path
        from tools.workload import sample

        path = Path(__file__).resolve().parents[1] / 'sample_data' / 'sample.hex'
        golden = bytes.fromhex(path.read_text())
        self.assertEqual(golden, sample())
        source = ShortReader(golden)
        scan = Scan.decode(read_frame(source))
        self.assertEqual(scan.request_count, 2)
        self.assertEqual(len(scan.arena), 9)
        self.assertIsNone(read_frame(source))
