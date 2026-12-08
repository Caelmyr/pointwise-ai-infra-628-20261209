from dataclasses import dataclass

from .contracts import requests_for


@dataclass
class Footprint:
    requests: int = 0
    empty_requests: int = 0
    spans: int = 0
    bytes_available: int = 0
    values: int = 0
    reversed_values: int = 0
    odd_stride_values: int = 0
    max_request_values: int = 0

    def include(self, scan):
        batch = Footprint(bytes_available=len(scan.arena))
        for request in requests_for(scan):
            batch.requests += 1
            batch.empty_requests += int(request.count == 0)
            batch.spans += len(request.spans)
            batch.values += request.count
            batch.max_request_values = max(batch.max_request_values, request.count)
            for _, length, step in request.spans:
                if length < 2:
                    continue
                if step < 0:
                    batch.reversed_values += length
                if step % 2:
                    batch.odd_stride_values += length
        self.requests += batch.requests
        self.empty_requests += batch.empty_requests
        self.spans += batch.spans
        self.bytes_available += batch.bytes_available
        self.values += batch.values
        self.reversed_values += batch.reversed_values
        self.odd_stride_values += batch.odd_stride_values
        self.max_request_values = max(self.max_request_values, batch.max_request_values)
