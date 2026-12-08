import random
import struct
import unittest

from marginmux.reduce.service import NativeReducers
from marginmux.wire.contracts import NO_INDEX, RECEIPT, Scan
from tools.workload import encode, frame


class TestReduce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reducer = NativeReducers()

    def receipt(self, values, limit, route=91):
        packed = bytearray(struct.pack(f'<{len(values)}h', *values))
        return self.reducer.reduce_cells(packed, route, limit)

    def test_exact_unsigned_width_and_edge_threshold(self):
        self.assertEqual(self.receipt([4, 32767, -32768, 32767], 65535),
                         (91, 4, -32768, 32767, 65535, 2, 1, 2))

    def test_no_samples_vs_zero_width(self):
        self.assertEqual(self.receipt([], 0), (91, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0))
        self.assertEqual(self.receipt([-2, -2], 0), (91, 2, -2, -2, 0, 0, 0, 2))
        self.assertEqual(self.receipt([-2, -2], 1), (91, 2, -2, -2, 0, 0, 0, 1))

    def test_first_occurrence_uses_logical_order(self):
        arena = struct.pack('<8h', 1, 999, -5, 999, -5, 999, 7, 7)
        scan = Scan.decode(encode(0, [(17, 0, 3, 13)], [(8, 3, -4), (14, 2, -2), (0, 1, 0)], arena)[4:])
        self.assertEqual(RECEIPT.unpack(self.reducer.run(scan)), (17, 6, -5, 7, 12, 0, 3, 1))

    def test_packed_batch_accounts_for_empty_and_tail_rows(self):
        # TRAP-33, TRAP-59
        runs = [(0, 1, 0), (1, 1, 0), (4, 1, 0)]
        requests = [(3, 2, 1, 0), (3, 3, 0, 0), (19, 0, 2, 3)]
        scan = Scan.decode(encode(0, requests, runs, b'\x03\0\xff\xaa\xec\xff')[4:])
        expected = [(3, 1, -20, -20, 0, 0, 0, 2), (3, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0),
                    (19, 2, -256, 3, 259, 1, 0, 2)]
        self.assertEqual(list(RECEIPT.iter_unpack(self.reducer.run(scan))), expected)

    def test_empty_arena_with_only_empty_requests(self):
        scan = Scan.decode(encode(0, [(2, 0, 0, 0), (4, 0, 0, 1)], [], b'')[4:])
        self.assertEqual(list(RECEIPT.iter_unpack(self.reducer.run(scan))), [
            (2, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0), (4, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0)])

    def test_generated_outputs_match_eager_struct_reference(self):
        rng = random.Random(22)
        for index in range(4):
            scan = Scan.decode(frame(rng, index, 57, 'mixed')[4:])
            output = list(RECEIPT.iter_unpack(self.reducer.run(scan)))
            spans = list(struct.iter_unpack('<IIi', scan.spans))
            expected = []
            for route, first, length, limit in struct.iter_unpack('<IIII', scan.requests):
                cells = []
                for offset, count, step in spans[first:first + length]:
                    cells.extend(struct.unpack_from('<h', scan.arena, offset + step * i)[0] for i in range(count))
                if not cells:
                    expected.append((route, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0))
                    continue
                low = min(cells)
                high = max(cells)
                width = high - low
                expected.append((route, len(cells), low, high, width, cells.index(low), cells.index(high),
                                 2 if width >= limit else 1))
            self.assertEqual(output, expected)

    def test_opaque_route_ids_are_not_deduplicated_or_sorted(self):
        requests = [(0xffffffff, 0, 1, 0), (1, 0, 1, 1), (0xffffffff, 0, 1, 0)]
        scan = Scan.decode(encode(0, requests, [(0, 1, 0)], b'\xff\xff')[4:])
        actual = list(RECEIPT.iter_unpack(self.reducer.run(scan)))
        self.assertEqual([item[0] for item in actual], [0xffffffff, 1, 0xffffffff])
        self.assertEqual([item[-1] for item in actual], [2, 1, 2])

    def test_split_or_reverse_physical_placement_preserves_logical_receipt(self):
        cells = [7, -2, 7, 11, -2, 6, -1, 9, 0]
        rng = random.Random(7712)
        for variant in range(12):
            if variant % 3 == 0:
                cuts = (0, 2, 3, 9)
            elif variant % 3 == 1:
                cuts = (0, 1, 7, 9)
            else:
                cuts = (0, 9)
            arena = bytearray(rng.randbytes(280))
            spans = []
            for part, (first, end) in enumerate(zip(cuts, cuts[1:])):
                step = (-1 if (part + variant) % 2 else 1) * (variant % 5 + 2)
                base = 35 + 85 * part
                for index, cell in enumerate(cells[first:end]):
                    struct.pack_into('<h', arena, base + index * step, cell)
                spans.append((base, end - first, step))
            requests = [(41, 0, len(spans), 13), (41, 0, len(spans), 14)]
            scan = Scan.decode(encode(0, requests, spans, arena)[4:])
            expected = [(41, 9, -2, 11, 13, 1, 3, 2), (41, 9, -2, 11, 13, 1, 3, 1)]
            with self.subTest(variant=variant):
                self.assertEqual(list(RECEIPT.iter_unpack(self.reducer.run(scan))), expected)

    def test_reversing_logical_order_changes_first_tie(self):
        arena = bytes.fromhex('fdff 0400 fcff 0400 fcff 0100')
        spans = [(0, 6, 2), (10, 6, -2)]
        scan = Scan.decode(encode(0, [(6, 0, 1, 8), (6, 1, 1, 8)], spans, arena)[4:])
        self.assertEqual(list(RECEIPT.iter_unpack(self.reducer.run(scan))), [
            (6, 6, -4, 4, 8, 2, 1, 2),
            (6, 6, -4, 4, 8, 1, 2, 2),
        ])

    def test_maximum_request_table_writes_last_record_and_index(self):
        arena = struct.pack('<h', -6)
        requests = [(index, 0, 1, index % 2) for index in range(16384)]
        scan = Scan.decode(encode(0, requests, [(0, 1, 0)], arena)[4:])
        actual = self.reducer.run(scan)
        self.assertEqual(len(actual), len(requests) * RECEIPT.size)
        for index, route in ((0, 0), (4097, 4097), (16383, 16383)):
            self.assertEqual(RECEIPT.unpack_from(actual, index * RECEIPT.size),
                             (route, 1, -6, -6, 0, 0, 0, 1 if index % 2 else 2))
