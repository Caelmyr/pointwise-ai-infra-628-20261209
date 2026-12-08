from io import BytesIO
import struct
import subprocess
import sys
import unittest

from marginmux.session.client import StreamClient
from marginmux.wire.contracts import MAX_FRAME, NO_INDEX, Scan, Status, encode_scan_body
from marginmux.wire.service import FramingError, read_frame, write_frame


def reply(sequence, status, index, records=b''):
    buffer = BytesIO()
    write_frame(buffer, struct.pack('<QII', sequence, status, index), records)
    return buffer.getvalue()


def record(route):
    return struct.pack('<IIhhIIII', route, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0)


class TestClient(unittest.TestCase):
    def client(self, data):
        return StreamClient(BytesIO(data), BytesIO())

    def test_rejection_keeps_next_sequence(self):
        client = self.client(reply(0, 4, 0) + reply(0, 0, 1, record(9)) + reply(1, 0, 0))
        first = client.submit([(9, 0, 1, 4)], [(0, 2, 2)], b'')
        self.assertEqual((first.accepted, first.sequence, first.status, first.index), (False, 0, Status.GEOMETRY, 0))
        self.assertEqual(first.records, ())
        self.assertEqual(client.next_sequence, 0)
        second = client.submit([(9, 0, 0, 0)], [], b'')
        self.assertTrue(second.accepted)
        self.assertEqual(second.records[0][0], 9)
        self.assertEqual(client.next_sequence, 1)
        self.assertTrue(client.submit([], [], b'').accepted)
        self.assertEqual(client.next_sequence, 2)
        client.destination.seek(0)
        self.assertEqual([Scan.decode(read_frame(client.destination)).sequence for _ in range(3)], [0, 0, 1])
        self.assertIsNone(read_frame(client.destination))

    def test_wrong_sequence_disables_session(self):
        client = self.client(reply(2, 0, 0))
        with self.assertRaisesRegex(FramingError, 'sequence'):
            client.submit([], [], b'')
        self.assertEqual(client.next_sequence, 0)
        with self.assertRaisesRegex(FramingError, 'unusable'):
            client.submit([], [], b'')

    def test_missing_reply_disables_session(self):
        client = self.client(b'')
        with self.assertRaisesRegex(FramingError, 'missing'):
            client.submit([], [], b'')
        self.assertTrue(client.closed)

    def test_wrong_route_and_count_are_detected(self):
        for wire, message in ((reply(0, 0, 1, record(13)), 'route'), (reply(0, 0, 0), 'count')):
            with self.subTest(message=message):
                client = self.client(wire)
                with self.assertRaisesRegex(FramingError, message):
                    client.submit([(9, 0, 0, 0)], [], b'')
                self.assertEqual(client.next_sequence, 0)

    def test_rejection_index_is_checked(self):
        cases = [(reply(0, 2, 0), 'unexpected'), (reply(0, 4, 2), 'out of range')]
        for wire, message in cases:
            with self.subTest(message=message):
                client = self.client(wire)
                with self.assertRaisesRegex(FramingError, message):
                    client.submit([(9, 0, 0, 0)], [], b'')

    def test_encoder_limit_does_not_write_partial_request(self):
        client = self.client(reply(0, 0, 0))
        with self.assertRaisesRegex(ValueError, '8 MiB'):
            client.submit([], [], bytes(MAX_FRAME))
        self.assertFalse(client.closed)
        self.assertEqual(client.destination.getvalue(), b'')
        self.assertTrue(client.submit([], [], b'').accepted)

    def test_encoder_byte_contract(self):
        arena = b'z\xff\xff'
        body = encode_scan_body(66, [(0xffffffff, 0, 1, 65535)], [(1, 1, -90)], arena)
        golden = (struct.pack('<QIIII', 66, 1, 1, 3, 0) + struct.pack('<IIII', 0xffffffff, 0, 1, 65535)
                  + struct.pack('<IIi', 1, 1, -90) + arena)
        self.assertEqual(body, golden)

    def test_client_interacts_with_actual_runner(self):
        command = [sys.executable, '-B', '-m', 'marginmux', '--summary']
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            client = StreamClient(proc.stdout, proc.stdin)
            result = client.submit([(12, 0, 2, 10), (9, 1, 1, 8)], [(1, 2, 3), (4, 2, -3)],
                                   b'x\xff\xffx\x08\x00')
            self.assertEqual(result.records, ((12, 4, -1, 8, 9, 0, 1, 1), (9, 2, -1, 8, 9, 1, 0, 2)))
            proc.stdin.close()
            self.assertEqual(proc.stdout.read(), b'')
            self.assertEqual(proc.stderr.read(), b'frames=1 rejected=0 receipts=2\n')
            self.assertEqual(proc.wait(timeout=5), 0)
