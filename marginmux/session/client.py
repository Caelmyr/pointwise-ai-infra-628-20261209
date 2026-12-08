from dataclasses import dataclass

from marginmux.wire.contracts import NO_INDEX, Status, decode_reply, encode_scan_body
from marginmux.wire.service import FramingError, read_frame, write_frame


@dataclass(frozen=True)
class ReceiptBatch:
    sequence: int
    status: Status
    index: int
    records: tuple

    @property
    def accepted(self):
        return self.status == Status.OK


class StreamClient:
    def __init__(self, source, destination):
        self.source = source
        self.destination = destination
        self.next_sequence = 0
        self.closed = False

    def submit(self, requests, spans, arena):
        if self.closed:
            raise FramingError('session is unusable after a transport error')
        body = encode_scan_body(self.next_sequence, requests, spans, arena)
        try:
            write_frame(self.destination, body)
            batch = self.receive(requests)
        except (ValueError, OSError, FramingError):
            self.closed = True
            raise
        if batch.accepted:
            self.next_sequence += 1
        return batch

    def receive(self, requests):
        raw = read_frame(self.source)
        if raw is None:
            raise FramingError('missing reply')
        sequence, status, index, records = decode_reply(raw)
        if sequence != self.next_sequence:
            raise FramingError('reply sequence does not match the request')
        if status == Status.OK:
            if index != len(requests):
                raise FramingError('reply count does not match the request')
            for request, receipt in zip(requests, records):
                if request[0] != receipt[0]:
                    raise FramingError('reply route does not match the request')
        elif status in (Status.FRAME, Status.SEQUENCE):
            if index != NO_INDEX:
                raise FramingError('frame rejection has an unexpected request index')
        elif index >= len(requests):
            raise FramingError('request rejection index is out of range')
        return ReceiptBatch(sequence, status, index, tuple(records))
