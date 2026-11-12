"""Host filesystem boundaries; elapsed guest clocks are diagnostic only."""
import contextlib
import json
import time
from pathlib import Path


class PhaseMarkers:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.count = 0
        self.records = []

    @contextlib.contextmanager
    def phase(self, name):
        label = f'{self.count:04d}_{name}'
        self.count += 1
        prefix = self.folder / label
        prefix.with_suffix('.begin').write_text('begin\n')
        started = time.time_ns()
        success = False
        try:
            yield
            success = True
        finally:
            ended = time.time_ns()
            prefix.with_suffix('.end').write_text('end\n')
            self.records.append(dict(label=label, name=name, success=success,
                                     diagnostic_guest_realtime_s=(ended-started)*1e-9))
            (self.folder/'phases.json').write_text(json.dumps(self.records, indent=2)+'\n')


class NoMarkers:
    @contextlib.contextmanager
    def phase(self, name):
        yield
