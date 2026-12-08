from dataclasses import dataclass

from marginmux.wire.contracts import REQUEST, SPAN, Reject, Status

MAX_REFERENCES = 262144
MAX_VALUES = 8 * 1024 * 1024


@dataclass(frozen=True)
class RequestLayout:
    route: int
    limit: int
    count: int
    spans: list


def geometry_valid(offset, count, stride, size):
    if count == 0:
        return True
    if count > 1 and -2 < stride < 2:
        return False
    final = offset + (count - 1) * stride
    return min(offset, final) >= 0 and max(offset, final) + 2 <= size


def requests_for(scan):
    span_count = len(scan.spans) // SPAN.size
    arena_size = len(scan.arena)
    references = 0
    values = 0
    for index, (route, first, length, limit) in enumerate(REQUEST.iter_unpack(scan.requests)):
        if first > span_count or length > span_count - first or limit > 65535:
            raise Reject(Status.REQUEST, index)
        references += length
        if references > MAX_REFERENCES:
            raise Reject(Status.BUDGET, index)
        run = scan.spans[first * SPAN.size:(first + length) * SPAN.size]
        spans = []
        count = 0
        for offset, width, stride in SPAN.iter_unpack(run):
            if not geometry_valid(offset, width, stride, arena_size):
                raise Reject(Status.GEOMETRY, index)
            count += width
            values += width
            if values > MAX_VALUES:
                raise Reject(Status.BUDGET, index)
            if width:
                spans.append((offset, width, stride))
        yield RequestLayout(route, limit, count, spans)
