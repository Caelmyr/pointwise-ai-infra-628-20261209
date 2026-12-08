from .contracts import LENGTH, MAX_FRAME


class FramingError(Exception):
    pass


def read_exact(source, data, *, allow_eof=False):
    view = memoryview(data)
    offset = 0
    while offset < len(view):
        count = source.readinto(view[offset:])
        if not count:
            if offset == 0 and allow_eof:
                return False
            raise FramingError('truncated frame')
        offset += count
    return True


def read_frame(source):
    length = bytearray(LENGTH.size)
    if not read_exact(source, length, allow_eof=True):
        return None
    size, = LENGTH.unpack(length)
    if size > MAX_FRAME:
        raise FramingError('frame exceeds 8 MiB')
    payload = bytearray(size)
    read_exact(source, payload)
    return payload


def write_all(destination, data):
    view = memoryview(data)
    offset = 0
    while offset < len(view):
        count = destination.write(view[offset:])
        if not count:
            raise OSError('stream made no progress')
        offset += count


def write_frame(destination, header, records=b''):
    write_all(destination, LENGTH.pack(len(header) + len(records)))
    write_all(destination, header)
    if records:
        write_all(destination, records)
    destination.flush()
