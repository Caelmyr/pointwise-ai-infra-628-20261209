import sys

from marginmux.wire.contracts import decode_reply
from marginmux.wire.service import FramingError, read_frame


def main():
    try:
        while (frame := read_frame(sys.stdin.buffer)) is not None:
            sequence, status, index, receipts = decode_reply(frame)
            print(f'{sequence} {status.name} {index}')
            for route, count, low, high, width, low_at, high_at, decision in receipts:
                print(f'  {route} {count} {low} {high} {width} {low_at} {high_at} {decision}')
    except (ValueError, FramingError) as exc:
        print(f'decode: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
