# MarginMux

MarginMux is a binary stream processor for auditing routing margins collected from a mixture-of-experts inference worker. It turns a set of logical sample bands in a frame into receipts for the admission monitor. A receipt carries the margin range, the positions of its first extrema and the threshold decision for one request.

Use Linux, Python 3.11 or newer, and a C11 compiler. There are no package dependencies.

```sh
make
make test
python3 -B -m tools.workload --sample | python3 -B -m marginmux --summary | python3 -B -m tools.decode
```

The service reads one binary frame at a time from stdin and sends its entire reply to stdout before reading the next frame. `--summary` emits aggregate session counts on stderr after clean EOF. The labels and binary formats are in [the protocol specification](docs/SPEC.md). A text golden vector is in [the sample fixture](sample_data/sample.hex).

Generate deterministic replay streams and time complete sessions on two prebuilt checkouts using the same Python and C flags. The `aligned` workload uses even byte strides, with both even and odd offsets. The `mixed` workload also includes odd byte strides. The default stream includes 36 frames and 1,536 requests per frame.

```sh
python3 -B -m tools.workload --profile aligned > aligned.stream
python3 -B -m tools.workload --profile mixed > mixed.stream
python3 -B -m tools.inspect_stream < mixed.stream
python3 -B -m tools.replay aligned.stream /path/to/baseline /path/to/candidate --repeat 7
python3 -B -m tools.replay mixed.stream /path/to/baseline /path/to/candidate --repeat 7
```

The replay runner includes process startup, input, computation, reply transfer and process exit. It checks every reply byte by digest after timing. It reports the median of the per-round ratios after an untimed warm-up of each version. Choose one available CPU for both processes when comparing throughput under shared load.

With the images in the Dockerfile already present, the container build needs no package downloads. `docker compose run --rm -T marginmux` runs the same entry. The image also supports `python3 -B -m unittest discover -v` with its entrypoint overridden.
