import argparse
import sys

from .reduce.service import NativeReducers
from .session.service import Session
from .wire.service import FramingError


def main(reducer_type=NativeReducers):
    parser = argparse.ArgumentParser(description='Stream MoE routing-margin receipts')
    parser.add_argument('--summary', action='store_true', help='write session counts to stderr')
    args = parser.parse_args()
    try:
        reducer = reducer_type()
        totals = Session(reducer.run).serve(sys.stdin.buffer, sys.stdout.buffer)
    except (FramingError, OSError) as exc:
        print(f'marginmux: {exc}', file=sys.stderr)
        return 2
    if args.summary:
        print(f'frames={totals.accepted} rejected={totals.rejected} receipts={totals.receipts}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
