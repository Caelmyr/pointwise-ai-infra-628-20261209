import argparse
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter_ns


@dataclass(frozen=True)
class Measurement:
    ms: float
    bytes: int
    sha256: str
    summary: str

    @property
    def evidence(self):
        return self.bytes, self.sha256, self.summary


def replay(checkout, input_path):
    command = [sys.executable, '-B', '-m', 'marginmux', '--summary']
    with input_path.open('rb') as source:
        start = perf_counter_ns()
        run = subprocess.run(command, cwd=checkout, stdin=source, capture_output=True, timeout=90)
        elapsed = (perf_counter_ns() - start) / 1e6
    summary = run.stderr.decode(errors='replace').strip()
    if run.returncode:
        raise RuntimeError(f'{checkout}: child exited {run.returncode}: {summary}')
    return Measurement(elapsed, len(run.stdout), sha256(run.stdout).hexdigest(), summary)


def compare(baseline, candidate, input_path, repeats, output):
    initial = replay(baseline, input_path)
    if replay(candidate, input_path).evidence != initial.evidence:
        raise RuntimeError('warm-up replies differ')
    results = []
    for index in range(repeats):
        order = ('baseline', 'candidate') if index % 2 == 0 else ('candidate', 'baseline')
        homes = {'baseline': baseline, 'candidate': candidate}
        measurements = {name: replay(homes[name], input_path) for name in order}
        if any(item.evidence != initial.evidence for item in measurements.values()):
            raise RuntimeError(f'round {index + 1} replies differ')
        speedup = measurements['baseline'].ms / measurements['candidate'].ms
        results.append(speedup)
        print(json.dumps({'round': index + 1, 'order': order, 'measurements': {
            name: asdict(value) for name, value in measurements.items()}, 'speedup': speedup}), file=output)
    return statistics.median(results)


def main():
    parser = argparse.ArgumentParser(description='Time complete CLI sessions and compare receipt digests')
    parser.add_argument('input', type=Path)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--repeat', type=int, default=7)
    args = parser.parse_args()
    if args.repeat < 1 or not args.input.is_file():
        parser.error('provide an input file and at least one repeat')
    try:
        result = compare(args.baseline, args.candidate, args.input, args.repeat, sys.stdout)
        print(json.dumps({'median_paired_speedup': result}))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print(f'replay: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
