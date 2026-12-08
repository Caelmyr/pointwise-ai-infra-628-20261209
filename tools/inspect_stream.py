import argparse
from dataclasses import asdict
import hashlib
import json
import sys

from marginmux.layout.footprint import Footprint
from marginmux.wire.contracts import LENGTH, Reject, Scan, Status
from marginmux.wire.service import FramingError, read_frame


def inspect(source):
    footprint = Footprint()
    frames = 0
    status_counts = {status.name: 0 for status in Status}
    digest = hashlib.sha256()
    while (payload := read_frame(source)) is not None:
        frames += 1
        digest.update(LENGTH.pack(len(payload)))
        digest.update(payload)
        try:
            scan = Scan.decode(payload)
            footprint.include(scan)
        except Reject as exc:
            status_counts[exc.status.name] += 1
        else:
            status_counts[Status.OK.name] += 1
    return {'frames': frames, 'input_sha256': digest.hexdigest(), 'status_counts': status_counts,
            'layout': asdict(footprint)}


def main():
    parser = argparse.ArgumentParser(description='Describe routing layout and wire validity without running a session')
    parser.parse_args()
    try:
        print(json.dumps(inspect(sys.stdin.buffer), sort_keys=True))
    except FramingError as exc:
        print(f'inspect: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
