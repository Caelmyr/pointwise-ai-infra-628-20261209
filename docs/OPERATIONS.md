# Operating the stream

A producer can open one process per worker stream. Write and flush a complete scan, then consume its complete reply before sending another scan on the same connection. A rejected complete scan can be resubmitted with the corrected payload at the same expected sequence. Restart the connection at sequence zero after a transport error.

To diagnose a capture without opening a live worker connection, use `tools.inspect_stream` to report geometry counts and input identity. It checks the frame and layout independently of session order. `tools.decode` reads the service's binary replies and prints one record per line for log inspection.

When reporting a run, keep the capture digest, replay parameters, platform, Python version, C compiler and flags, exit status, reply digest and full session counts together. This makes resource measurements and receipt comparisons reproducible.
