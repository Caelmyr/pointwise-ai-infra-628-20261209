from marginmux.wire.contracts import Scan, Reject, Status, NO_INDEX, RECEIPT
from marginmux.wire.service import read_frame, write_frame

from .contracts import Outcome, Totals


class Session:
    def __init__(self, reduce_frame):
        self.reduce_frame = reduce_frame
        self.expected = 0
        self.totals = Totals()

    def dispatch(self, frame):
        """Prepare a reply. The stream commits it once transmission succeeds."""
        try:
            scan = Scan.decode(frame)
        except Reject as exc:
            sequence = int.from_bytes(frame[:8], 'little') if len(frame) >= 8 else 0
            return Outcome(sequence, exc.status, exc.index)
        if scan.sequence != self.expected:
            return Outcome(scan.sequence, Status.SEQUENCE, NO_INDEX)
        try:
            records = self.reduce_frame(scan)
        except Reject as exc:
            return Outcome(scan.sequence, exc.status, exc.index)
        if len(records) != scan.request_count * RECEIPT.size:
            raise OSError('reducer returned the wrong number of receipt bytes')
        return Outcome(scan.sequence, Status.OK, scan.request_count, records)

    def commit(self, outcome):
        if outcome.status == Status.OK:
            if self.expected != outcome.sequence:
                raise ValueError('successful reply is out of sequence')
            self.expected += 1
        self.totals.record(outcome)

    def accept(self, frame):
        """In-process entry for one complete frame body and its reply."""
        outcome = self.dispatch(frame)
        self.commit(outcome)
        return outcome

    def reset(self):
        """Start a new logical connection when reusing a reducer in process."""
        self.expected = 0
        self.totals = Totals()

    def serve(self, source, destination):
        while True:
            frame = read_frame(source)
            if frame is None:
                return self.totals
            outcome = self.dispatch(frame)
            write_frame(destination, outcome.header, outcome.records)
            self.commit(outcome)
