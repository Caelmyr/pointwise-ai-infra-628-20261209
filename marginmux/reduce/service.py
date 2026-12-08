import ctypes as c
from pathlib import Path
from struct import Struct

from marginmux.layout.contracts import requests_for
from marginmux.layout.service import ArenaReader
from marginmux.wire.contracts import RECEIPT, SPAN, NO_INDEX, Reject, Status

PACKED_ROW = Struct('<IIII')


def address(data, offset=0):
    if not data:
        return None
    return c.byref(c.c_ubyte.from_buffer(data, offset))


def bind(library, name, types, result=None):
    function = getattr(library, name)
    function.argtypes = types
    function.restype = result
    return function


def region_pointer(view, keepers):
    """Return the raw address of a contiguous byte buffer view.

    Writable views are used zero-copy.  Read-only views (for example bytes
    frames handed to the in-process API) are copied into a short-lived
    bytearray whose backing is kept alive until the native call returns.
    """
    try:
        buffer = c.c_ubyte.from_buffer(view)
        keepers.append(buffer)
        return c.addressof(buffer)
    except (TypeError, ValueError):
        copy = bytearray(view)
        buffer = c.c_ubyte.from_buffer(copy)
        keepers.append(copy)
        keepers.append(buffer)
        return c.addressof(buffer)


class NativeReducers:
    def __init__(self, path=None):
        if path is None:
            path = Path(__file__).resolve().parents[2] / 'build' / 'libmarginmux.so'
        self.lib = c.CDLL(str(path))
        self.one = bind(self.lib, 'packed_reduce', [c.c_void_p, c.c_uint32, c.c_uint32, c.c_uint32, c.c_void_p])
        self.batch = bind(self.lib, 'packed_frame', [c.c_void_p, c.c_void_p, c.c_uint32, c.c_void_p])
        self.scan = bind(self.lib, 'mm_scan_reduce', [
            c.c_void_p, c.c_uint32,
            c.c_void_p, c.c_uint32,
            c.c_void_p, c.c_uint32,
            c.c_void_p, c.c_uint32,
            c.POINTER(c.c_uint32),
        ], c.c_uint32)

    def reduce_cells(self, cells, route, limit):
        result = bytearray(RECEIPT.size)
        self.one(address(cells), len(cells) // 2, route, limit, address(result))
        return RECEIPT.unpack(result)

    @staticmethod
    def pack(scan):
        reader = ArenaReader(scan.arena)
        layouts = list(requests_for(scan))
        cells = bytearray(2 * sum(layout.count for layout in layouts))
        table = bytearray(len(layouts) * PACKED_ROW.size)
        offset = 0
        for index, layout in enumerate(layouts):
            PACKED_ROW.pack_into(table, index * PACKED_ROW.size, offset, layout.count, layout.route, layout.limit)
            offset = reader.gather_into(cells, offset, layout)
        return cells, table

    def run_legacy(self, scan):
        """Reference Python layout expansion plus the original batch reducer."""
        cells, table = self.pack(scan)
        result = bytearray(scan.request_count * RECEIPT.size)
        if result:
            self.batch(address(cells), address(table), scan.request_count, address(result))
        return result

    def run(self, scan):
        request_count = scan.request_count
        result = bytearray(request_count * RECEIPT.size)
        if request_count == 0:
            return result
        keepers = []
        try:
            request_ptr = region_pointer(scan.requests, keepers)
            span_ptr = region_pointer(scan.spans, keepers)
            arena_ptr = region_pointer(scan.arena, keepers)
            out_buffer = c.c_ubyte.from_buffer(result)
            keepers.append(out_buffer)
            reject_index = c.c_uint32(NO_INDEX)
            status = self.scan(
                request_ptr, request_count,
                span_ptr, len(scan.spans) // SPAN.size,
                arena_ptr, len(scan.arena),
                c.addressof(out_buffer), len(result),
                c.byref(reject_index),
            )
        except Reject:
            raise
        except (OSError, c.ArgumentError, TypeError, ValueError):
            # Any environment where the merged entry cannot run falls back to
            # the reviewed Python gather path.
            return self.run_legacy(scan)
        if status != Status.OK:
            raise Reject(Status(status), reject_index.value)
        return result
