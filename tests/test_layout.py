import struct
import unittest

from marginmux.layout.contracts import RequestLayout, geometry_valid, requests_for
from marginmux.layout.footprint import Footprint
from marginmux.layout.service import ArenaReader
from marginmux.wire.contracts import Reject, Scan, Status
from tools.workload import encode


def make_scan(requests, spans, arena):
    return Scan.decode(encode(0, requests, spans, arena)[4:])


class TestLayout(unittest.TestCase):
    def test_accepts_signed_steps_odd_offsets_and_last_cell(self):
        for spec in [(1, 4, 3), (10, 4, -3), (10, 1, -2147483648), (10, 1, 0)]:
            with self.subTest(spec=spec):
                self.assertTrue(geometry_valid(*spec, 12))

    def test_rejects_straddles_wraps_and_overlapping_cell_bytes(self):
        for spec in [(11, 1, 0), (1, 2, -2), (10, 2, 2), (1, 3, 1), (1, 2, 0),
                     (0xffffffff, 1, 0), (1, 0xffffffff, -2147483648)]:
            with self.subTest(spec=spec):
                self.assertFalse(geometry_valid(*spec, 12))

    def test_empty_span_ignores_unused_geometry(self):
        scan = make_scan([(2, 0, 1, 0)], [(0xffffffff, 0, -2147483648)], b'')
        self.assertEqual(list(requests_for(scan)), [RequestLayout(2, 0, 0, [])])

    def test_gather_matches_byte_oracle_for_many_strides(self):
        # TRAP-34
        arena = bytes(range(63))
        reader = ArenaReader(memoryview(arena))
        for stride in (-7, -6, -5, -4, -3, -2, 2, 3, 4, 5, 6, 7):
            for offset in (0, 1, 4, 5, 35, 36, 60, 61):
                for count in (1, 2, 3, 7):
                    if not geometry_valid(offset, count, stride, len(arena)):
                        continue
                    with self.subTest(stride=stride, offset=offset, count=count):
                        layout = RequestLayout(0, 0, count, [(offset, count, stride)])
                        expected = b''.join(arena[at:at + 2]
                                            for at in range(offset, offset + count * stride, stride))
                        self.assertEqual(reader.gather(layout), expected)

    def test_gather_into_preserves_adjacent_regions(self):
        reader = ArenaReader(memoryview(bytes(range(16))))
        dest = bytearray(b'x' * 12)
        end = reader.gather_into(dest, 2, RequestLayout(0, 0, 3, [(13, 2, -3), (5, 1, 0)]))
        self.assertEqual(end, 8)
        self.assertEqual(dest, b'xx' + bytes([13, 14, 10, 11, 5, 6]) + b'xxxx')

    def test_requests_share_descriptor_and_preserve_table_order(self):
        scan = make_scan([(4, 1, 1, 2), (2, 0, 2, 1), (4, 2, 0, 0)],
                         [(3, 2, -3), (0, 1, 0)], b'abcde')
        first, second, third = requests_for(scan)
        self.assertEqual((first.route, first.count, first.spans), (4, 1, [(0, 1, 0)]))
        self.assertEqual((second.route, second.count, second.spans), (2, 3, [(3, 2, -3), (0, 1, 0)]))
        self.assertEqual((third.route, third.count, third.spans), (4, 0, []))

    def test_first_bad_request_index_and_reason(self):
        cases = (
            ([(0, 0, 0, 0), (1, 1, 1, 0)], Status.REQUEST),
            ([(0, 0, 0, 0), (1, 0, 1, 65536)], Status.REQUEST),
            ([(0, 0, 0, 0), (1, 0, 1, 1)], Status.GEOMETRY),
        )
        for requests, reason in cases:
            scan = make_scan(requests, [(3, 1, 0)], b'abc')
            seq = requests_for(scan)
            self.assertEqual(next(seq).count, 0)
            with self.assertRaises(Reject) as raised:
                next(seq)
            self.assertEqual((raised.exception.status, raised.exception.index), (reason, 1))

    def test_footprint_counts_shared_spans_and_only_valid_frames(self):
        state = Footprint()
        requests = [(0, 0, 2, 0), (1, 0, 1, 0), (2, 2, 0, 0)]
        spans = [(7, 3, -3), (0, 2, 2)]
        state.include(make_scan(requests, spans, b' ' * 10))
        self.assertEqual((state.requests, state.empty_requests, state.spans, state.values), (3, 1, 3, 8))
        self.assertEqual((state.reversed_values, state.odd_stride_values, state.max_request_values), (6, 6, 5))
        with self.assertRaises(Reject):
            state.include(make_scan(requests, spans, b' ' * 5))
        self.assertEqual((state.requests, state.values, state.bytes_available), (3, 8, 10))

    def test_declared_overlapping_work_budget(self):
        span = (0, 2_796_203, 2)
        data = make_scan([(4, 0, 3, 2)], [span] * 3, bytes(2 * span[1]))
        with self.assertRaises(Reject) as raised:
            next(requests_for(data))
        self.assertEqual(raised.exception.status, Status.BUDGET)
