from io import BytesIO
import subprocess
import sys
import unittest

from marginmux.reduce.service import NativeReducers
from marginmux.session.service import Session
from marginmux.wire.contracts import NO_INDEX, Status, decode_reply
from marginmux.wire.service import read_frame
from tools.workload import encode, sample


class TestSession(unittest.TestCase):
    def setUp(self):
        self.session = Session(NativeReducers().run)

    def test_rejection_then_same_sequence_commits_once(self):
        # TRAP-57
        invalid = encode(0, [(7, 0, 1, 1)], [(0, 1, 0)], b'')
        valid = sample()
        source = BytesIO(invalid + valid + valid + encode(1, [], [], b''))
        out = BytesIO()
        totals = self.session.serve(source, out)
        self.assertEqual((totals.accepted, totals.rejected, totals.receipts), (2, 2, 2))
        out.seek(0)
        expected = [(0, Status.GEOMETRY, 0), (0, Status.OK, 2),
                    (0, Status.SEQUENCE, NO_INDEX), (1, Status.OK, 0)]
        for seq, status, index in expected:
            self.assertEqual(decode_reply(read_frame(out))[:3], (seq, status, index))
        self.assertIsNone(read_frame(out))

    def test_late_rejection_has_no_partial_receipts(self):
        outcome = self.session.accept(encode(0, [(1, 0, 1, 0), (8, 1, 1, 0)],
                                             [(0, 1, 0), (1, 1, 0)], b'\xff\x00')[4:])
        self.assertEqual((outcome.status, outcome.index, outcome.records), (Status.GEOMETRY, 1, b''))
        self.assertEqual(self.session.expected, 0)
        self.assertEqual(self.session.totals.receipts, 0)

    def test_output_failure_leaves_uncommitted_state(self):
        class BrokenOutput(BytesIO):
            def flush(self):
                raise OSError('disconnected')

        with self.assertRaisesRegex(OSError, 'disconnected'):
            self.session.serve(BytesIO(sample()), BrokenOutput())
        self.assertEqual(self.session.expected, 0)
        self.assertEqual(self.session.totals.accepted, 0)
        self.assertEqual(self.session.accept(sample()[4:]).status, Status.OK)

    def test_reset_clears_counts_and_reopens_sequence(self):
        self.session.accept(sample()[4:])
        self.session.accept(sample()[4:])
        self.session.reset()
        self.assertEqual((self.session.totals.accepted, self.session.totals.rejected), (0, 0))
        self.assertEqual(self.session.accept(sample()[4:]).status, Status.OK)

    def test_unknown_sequence_does_not_call_reducer(self):
        def reducer(_):
            self.fail('reducer was called for an unaccepted input')

        session = Session(reducer)
        self.assertEqual(session.accept(encode(33, [], [], b'')[4:]).status, Status.SEQUENCE)
        self.assertEqual(session.accept(b'').status, Status.FRAME)
        self.assertEqual(session.expected, 0)
        self.assertEqual(session.totals.rejected, 2)

    def test_reducer_size_mismatch_cannot_commit(self):
        session = Session(lambda _: b'\xaa')
        with self.assertRaisesRegex(OSError, 'wrong number'):
            session.accept(sample()[4:])
        self.assertEqual(session.expected, 0)

    def test_same_layout_reads_new_arena_in_one_session(self):
        previous = None
        for seq, value in enumerate((8, 11, 123, 4)):
            current = self.session.accept(encode(seq, [(1, 0, 1, 10)], [(0, 2, 2)],
                                                 bytes((0, 0, value, 0)))[4:])
            self.assertNotEqual(current.records, previous)
            receipt, = decode_reply(current.header + current.records)[3]
            self.assertEqual(receipt[-1], 2 if value >= 10 else 1)
            previous = current.records
        self.assertEqual(self.session.totals.receipts, 4)

    def test_cli_preserves_binary_output_and_report(self):
        cmd = [sys.executable, '-B', '-m', 'marginmux', '--summary']
        run = subprocess.run(cmd, input=sample(), capture_output=True, check=True, timeout=5)
        self.assertEqual(run.stderr, b'frames=1 rejected=0 receipts=2\n')
        payload = read_frame(BytesIO(run.stdout))
        seq, status, size, receipts = decode_reply(payload)
        self.assertEqual((seq, status, size), (0, Status.OK, 2))
        self.assertEqual(receipts[0], (19, 3, -9, 5, 14, 0, 1, 2))
        self.assertEqual(receipts[1], (21, 0, 0, 0, 0, NO_INDEX, NO_INDEX, 0))

    def test_cli_retains_previous_receipt_on_fatal_transport_error(self):
        command = [sys.executable, '-B', '-m', 'marginmux']
        run = subprocess.run(command, input=sample() + b'\x01\x02', capture_output=True, timeout=5)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stderr, b'marginmux: truncated frame\n')
        out = BytesIO(run.stdout)
        self.assertEqual(decode_reply(read_frame(out))[:3], (0, Status.OK, 2))
        self.assertIsNone(read_frame(out))

    def test_independent_sessions_share_reducer_and_keep_sequence_isolated(self):
        reducer = NativeReducers().run
        first = Session(reducer)
        second = Session(reducer)
        event = sample()[4:]
        a = first.accept(event)
        self.assertEqual(first.accept(event).status, Status.SEQUENCE)
        b = second.accept(event)
        self.assertEqual(a, b)
        first.accept(encode(1, [], [], b'')[4:])
        self.assertEqual((first.expected, second.expected), (2, 1))
        self.assertEqual((first.totals.rejected, second.totals.rejected), (1, 0))

    def test_structural_error_precedes_sequence_error(self):
        valid_future = encode(99, [], [], b'')[4:]
        invalid_future = bytearray(valid_future)
        invalid_future[20] = 1
        structural = self.session.accept(invalid_future)
        stale = self.session.accept(valid_future)
        self.assertEqual((structural.sequence, structural.status, structural.index), (99, Status.FRAME, NO_INDEX))
        self.assertEqual((stale.sequence, stale.status, stale.index), (99, Status.SEQUENCE, NO_INDEX))
        self.assertEqual(self.session.expected, 0)

    def test_complete_rejected_frame_does_not_end_cli_session(self):
        invalid = b'\0\0\0\0'
        command = [sys.executable, '-B', '-m', 'marginmux', '--summary']
        run = subprocess.run(command, input=invalid + sample(), capture_output=True, check=True, timeout=5)
        source = BytesIO(run.stdout)
        self.assertEqual(decode_reply(read_frame(source)), (0, Status.FRAME, NO_INDEX, []))
        self.assertEqual(decode_reply(read_frame(source))[:3], (0, Status.OK, 2))
        self.assertIsNone(read_frame(source))
        self.assertEqual(run.stderr, b'frames=1 rejected=1 receipts=2\n')
