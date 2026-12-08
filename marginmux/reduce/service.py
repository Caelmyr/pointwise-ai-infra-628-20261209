import ctypes as c
from pathlib import Path
from struct import Struct

from marginmux.layout.contracts import requests_for
from marginmux.layout.service import ArenaReader
from marginmux.wire.contracts import RECEIPT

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


class NativeReducers:
    def __init__(self, path=None):
        if path is None:
            path = Path(__file__).resolve().parents[2] / 'build' / 'libmarginmux.so'
        self.lib = c.CDLL(str(path))
        self.one = bind(self.lib, 'packed_reduce', [c.c_void_p, c.c_uint32, c.c_uint32, c.c_uint32, c.c_void_p])
        self.batch = bind(self.lib, 'packed_frame', [c.c_void_p, c.c_void_p, c.c_uint32, c.c_void_p])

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

    def run(self, scan):
        cells, table = self.pack(scan)
        result = bytearray(scan.request_count * RECEIPT.size)
        if result:
            self.batch(address(cells), address(table), scan.request_count, address(result))
        return result
