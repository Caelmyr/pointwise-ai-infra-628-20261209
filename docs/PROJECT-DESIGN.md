# MarginMux engineering map

Domain `AI Infra 与底层算法`. Subdomain `原生性能优化`. Runtime entry `python3 -m marginmux`.

## Modules

| ID | Domain | Contract | Core | Tests |
| --- | --- | --- | --- | --- |
| M1 | Binary wire | Complete frame and reply views | `marginmux/wire/contracts.py`, `marginmux/wire/service.py` | `tests/test_wire.py` |
| M2 | Arena layout | Logical spans and physical address bounds | `marginmux/layout/contracts.py`, `marginmux/layout/service.py`, `marginmux/layout/footprint.py` | `tests/test_layout.py` |
| M3 | Margin reduction | Ordered native receipts | `marginmux/reduce/service.py`, `marginmux/reduce/packed.c`, `marginmux/reduce/receipt.h` | `tests/test_reduce.py` |
| M4 | Audit stream | Reply lifecycle and sequence commitment | `marginmux/session/contracts.py`, `marginmux/session/service.py`, `marginmux/session/client.py` | `tests/test_session.py`, `tests/test_client.py` |

The process owns the frame through dispatch. Native calls return synchronously before the next frame is read. The session tracks a sequence and aggregate counters. The layout inspector reads the same wire format without opening or advancing a session.

## Boundary cases

| ID | Input | Expected behavior | Contract | Test |
| --- | --- | --- | --- | --- |
| TRAP-34 | Reverse or odd byte stride | Select signed samples in the specified order | `marginmux/layout/service.py` | `tests/test_layout.py::TestLayout::test_gather_matches_byte_oracle_for_many_strides` |
| TRAP-33 | Empty interior request and tail row | Exact receipt count and values | `marginmux/reduce/packed.c` | `tests/test_reduce.py::TestReduce::test_packed_batch_accounts_for_empty_and_tail_rows` |
| TRAP-55 | Reads split at every byte | Return frames intact, distinguish EOF and empty payload | `marginmux/wire/service.py` | `tests/test_wire.py::TestWire::test_one_byte_reads_keep_frame_and_empty_frame_distinct` |
| TRAP-57 | Reject then retry, replay the accepted sequence | Preserve sequence and receipt count | `marginmux/session/service.py` | `tests/test_session.py::TestSession::test_rejection_then_same_sequence_commits_once` |
| TRAP-58 | Prefix or body ends mid-frame | Reject without a partial receipt | `marginmux/wire/service.py` | `tests/test_wire.py::TestWire::test_partial_prefix_and_body_raise` |
