class ArenaReader:
    def __init__(self, arena):
        self.bytes = arena
        self.even = arena[:len(arena) & ~1].cast('H')
        odd_end = len(arena) - (1 - (len(arena) & 1))
        self.odd = arena[1:max(1, odd_end)].cast('H')

    @staticmethod
    def stop(start, stride, count):
        end = start + stride * count
        return end if end >= 0 else None

    def copy_into(self, dest, base, offset, count, stride):
        size = 2 * count
        if count == 1 or stride == 2:
            dest[base:base + size] = self.bytes[offset:offset + size]
            return
        if stride % 2 == 0:
            words = self.odd if offset & 1 else self.even
            start, step = offset // 2, stride // 2
            stop = self.stop(start, step, count)
            dest[base:base + size] = words[start:stop:step].tobytes()
            return
        dest[base:base + size:2] = self.bytes[offset:self.stop(offset, stride, count):stride].tobytes()
        dest[base + 1:base + size:2] = self.bytes[
            offset + 1:self.stop(offset + 1, stride, count):stride
        ].tobytes()

    def gather_into(self, dest, base, layout):
        for offset, count, stride in layout.spans:
            self.copy_into(dest, base, offset, count, stride)
            base += 2 * count
        return base

    def gather(self, layout):
        data = bytearray(2 * layout.count)
        self.gather_into(data, 0, layout)
        return data
