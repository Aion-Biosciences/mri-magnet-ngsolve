from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class SafeStop(RuntimeError):pass
def check_stop():
    if (ROOT/'STOP').exists():raise SafeStop('User STOP file: no further solve, validation or figure stage may start')
