import argparse
import random
import sys

from marginmux.wire.contracts import LENGTH, encode_scan_body


def encode(sequence, requests, spans, arena):
    payload = encode_scan_body(sequence, requests, spans, arena)
    return LENGTH.pack(len(payload)) + payload


def sample():
    return encode(0, [(19, 0, 2, 10), (21, 2, 0, 0)], [(0, 2, 4), (7, 1, 0)],
                  bytes.fromhex('f7ff ef63 0500 44 0300'))


def frame(rng, sequence, routes, profile):
    size = max(4096, routes * 192 + (sequence % 17))
    arena = rng.randbytes(size)
    spans = []
    requests = []
    widths = (0, 1, 3, 8, 12, 20, 32, 64, 96, 151)
    strides = (2, 2, 2, 4, 8, 12, -2, -4, -8)
    if profile == 'mixed':
        strides += (3, 5, -5)
    for i in range(routes):
        length = rng.randrange(1, 5)
        if i % 21 == 0 and len(spans) >= length:
            first = rng.randrange(len(spans) - length + 1)
        else:
            first = len(spans)
            for _ in range(length):
                count = rng.choice(widths)
                stride = rng.choice(strides)
                min_offset = rng.randrange(0, size - 1 - max(0, count - 1) * abs(stride))
                offset = min_offset + max(0, count - 1) * max(0, -stride)
                spans.append((offset, count, stride))
        requests.append(((i * 4729) % (routes + 11), first, length, rng.randrange(40000, 65536)))
    return encode(sequence, requests, spans, arena)


def stream(seed, frames, routes, profile):
    rng = random.Random(seed)
    for sequence in range(frames):
        yield frame(rng, sequence, routes, profile)


def main():
    parser = argparse.ArgumentParser(description='Write a deterministic binary MarginMux stream')
    parser.add_argument('--seed', type=int, default=29483)
    parser.add_argument('--frames', type=int, default=36)
    parser.add_argument('--routes', type=int, default=1536)
    parser.add_argument('--profile', choices=('aligned', 'mixed'), default='aligned')
    parser.add_argument('--sample', action='store_true')
    args = parser.parse_args()
    if args.frames < 1 or not 1 <= args.routes <= 16384:
        parser.error('require positive frames and 1..16384 routes')
    source = (sample(),) if args.sample else stream(args.seed, args.frames, args.routes, args.profile)
    for payload in source:
        sys.stdout.buffer.write(payload)


if __name__ == '__main__':
    main()
