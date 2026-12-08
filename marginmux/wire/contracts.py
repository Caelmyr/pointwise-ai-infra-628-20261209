from dataclasses import dataclass
from enum import IntEnum
from struct import Struct

LENGTH = Struct('<I')
HEADER = Struct('<QIIII')
REQUEST = Struct('<IIII')
SPAN = Struct('<IIi')
REPLY = Struct('<QII')
RECEIPT = Struct('<IIhhIIII')
MAX_FRAME = 8 * 1024 * 1024
MAX_REQUESTS = 16384
MAX_SPANS = 131072
NO_INDEX = 0xffffffff


class Status(IntEnum):
    OK = 0
    FRAME = 1
    SEQUENCE = 2
    REQUEST = 3
    GEOMETRY = 4
    BUDGET = 5


class Reject(Exception):
    def __init__(self, status, index=NO_INDEX):
        super().__init__(status.name, index)
        self.status = status
        self.index = index


@dataclass(frozen=True)
class Scan:
    sequence: int
    requests: memoryview
    spans: memoryview
    arena: memoryview

    @classmethod
    def decode(cls, frame):
        if len(frame) < HEADER.size:
            raise Reject(Status.FRAME)
        sequence, requests, spans, size, flags = HEADER.unpack_from(frame)
        if flags or requests > MAX_REQUESTS or spans > MAX_SPANS:
            raise Reject(Status.FRAME)
        request_end = HEADER.size + requests * REQUEST.size
        span_end = request_end + spans * SPAN.size
        if span_end + size != len(frame):
            raise Reject(Status.FRAME)
        view = memoryview(frame)
        return cls(sequence, view[HEADER.size:request_end], view[request_end:span_end], view[span_end:])

    @property
    def request_count(self):
        return len(self.requests) // REQUEST.size


def reply_header(sequence, status, index):
    return REPLY.pack(sequence, status, index)


def decode_reply(frame):
    if len(frame) < REPLY.size:
        raise ValueError('short reply')
    sequence, code, index = REPLY.unpack_from(frame)
    status = Status(code)
    records = memoryview(frame)[REPLY.size:]
    size = index * RECEIPT.size if status == Status.OK else 0
    if len(records) != size:
        raise ValueError('wrong reply size')
    return sequence, status, index, list(RECEIPT.iter_unpack(records))


def encode_scan_body(sequence, requests, spans, arena):
    request_count = len(requests)
    span_count = len(spans)
    if request_count > MAX_REQUESTS or span_count > MAX_SPANS:
        raise ValueError('too many layout entries')
    size = HEADER.size + request_count * REQUEST.size + span_count * SPAN.size + len(arena)
    if size > MAX_FRAME:
        raise ValueError('frame exceeds 8 MiB')
    payload = bytearray(size)
    HEADER.pack_into(payload, 0, sequence, request_count, span_count, len(arena), 0)
    position = HEADER.size
    for row in requests:
        REQUEST.pack_into(payload, position, *row)
        position += REQUEST.size
    for row in spans:
        SPAN.pack_into(payload, position, *row)
        position += SPAN.size
    payload[position:] = arena
    return payload
