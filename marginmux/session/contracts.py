from dataclasses import dataclass

from marginmux.wire.contracts import REPLY, Status, reply_header


@dataclass(frozen=True)
class Outcome:
    sequence: int
    status: Status
    index: int
    records: bytes | bytearray = b''

    @property
    def header(self):
        return reply_header(self.sequence, self.status, self.index)

    @property
    def size(self):
        return REPLY.size + len(self.records)


@dataclass
class Totals:
    accepted: int = 0
    rejected: int = 0
    receipts: int = 0

    def record(self, outcome):
        if outcome.status == Status.OK:
            self.accepted += 1
            self.receipts += outcome.index
        else:
            self.rejected += 1
