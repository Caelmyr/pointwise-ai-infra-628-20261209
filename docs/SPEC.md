# Wire protocol

All integers are little-endian. A stream is a series of `u32` lengths followed by exactly that many payload bytes. A zero length is a complete frame. The maximum length is 8 MiB. An oversized prefix, partial prefix or partial payload terminates the process with code 2. Clean EOF returns code 0. Any earlier replies remain committed.

## Scan payload

| Field | Type | Meaning |
| --- | --- | --- |
| Sequence | u64 | Accepted sequence begins at zero and increases by one per accepted frame |
| Request count | u32 | Number of request rows, up to 16,384 |
| Span count | u32 | Number of span rows, up to 131,072 |
| Arena length | u32 | Arena length in bytes |
| Flags | u32 | Zero |
| Requests | repeated `(u32,u32,u32,u32)` | Route identifier, first span row, span row count, width threshold |
| Span rows | repeated `(u32,u32,i32)` | First byte offset, number of samples, byte stride |
| Arena | bytes | Raw signed 16-bit samples and any padding |

Requests refer to contiguous ranges of span rows in table order. They can share span rows. An empty range may begin at the end of the table. Unreferenced spans have no effect. A nonempty span reads its first sample from its byte offset and successive samples one signed byte stride apart. A sample always occupies two bytes. A count of one permits any stride and a count of zero ignores offset and stride. Multiple samples require stride magnitude of at least two. Byte offsets and strides do not require alignment. Every touched sample must fit inside the arena. Multiple logical positions can refer to the same physical sample through different spans.

The threshold is in `0..65535`. Work caps per frame are 262,144 referenced span rows and 8,388,608 logical values, counting every occurrence in every request. Span geometry is validated before charging its sample count. Request bounds and threshold come before its reference budget check.

## Reply payload

The header is `(u64 sequence, u32 status, u32 index)`. A success (`0`) has the request count as its index and appends one 28-byte receipt per request in the same order. A rejection appends no receipts and does not advance the expected sequence.

| Status | Meaning | Index |
| --- | --- | --- |
| `1` | Short header, nonzero flags, excessive counts or inconsistent payload length | `0xffffffff` |
| `2` | Unexpected sequence | `0xffffffff` |
| `3` | Request range or threshold invalid | First rejected request row |
| `4` | Referenced span addresses an invalid sample | First rejected request row |
| `5` | Request causes a frame work cap to be exceeded | First rejected request row |

The reply echoes the sequence from the first 8 bytes when available, or zero otherwise. Structural frame errors take precedence over sequence errors, which take precedence over request inspection. The service continues after any complete rejected frame.

A receipt has `(u32 route, u32 samples, i16 low, i16 high, u32 width, u32 low_index, u32 high_index, u32 decision)`. Indices are relative to the concatenated samples of the request, starting at zero. Tied extrema use their first logical positions. Width is the full signed range expressed as a nonnegative integer. Decision `2` means the width meets or exceeds the threshold. Decision `1` means it falls below. An empty request has count, extremes and width zero, both indices `0xffffffff`, and decision `0`. Route identifiers are opaque and may repeat even within a frame.
