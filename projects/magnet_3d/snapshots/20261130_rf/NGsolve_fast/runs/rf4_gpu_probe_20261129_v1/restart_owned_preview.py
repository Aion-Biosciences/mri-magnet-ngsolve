"""Stop only the previously recorded, verified RF preview server tree."""
import json
from pathlib import Path
import psutil

root = Path(__file__).resolve().parents[2]
parent = psutil.Process(87076)
command = parent.cmdline()
expected = root / '.venv-rf/Scripts/python.exe'
if Path(command[0]).resolve() != expected.resolve() or 'magnet_gui.server' not in command or '--port' not in command or command[command.index('--port') + 1] != '8779':
    raise RuntimeError('Recorded preview server identity does not match; no process stopped.')
owned = [parent] + parent.children(recursive=True)
identities = []
for process in owned:
    cmd = process.cmdline()
    is_server = 'magnet_gui.server' in cmd and '--port' in cmd and cmd[cmd.index('--port') + 1] == '8779'
    is_console = process.name().lower() == 'conhost.exe' and process.ppid() in {p.pid for p in owned}
    if not (is_server or is_console):
        raise RuntimeError(f'Unexpected descendant {process.pid}; no process stopped.')
    identities.append({'pid': process.pid, 'created_time': process.create_time(), 'cmdline': cmd})
for process, identity in reversed(list(zip(owned, identities))):
    try:
        if process.create_time() != identity['created_time']:
            raise RuntimeError('PID was reused; no replacement process will be signalled.')
        process.terminate()
    except psutil.NoSuchProcess:
        pass
gone, alive = psutil.wait_procs(owned, timeout=10)
if alive:
    raise RuntimeError(f'Preview server termination unconfirmed: {[p.pid for p in alive]}')
(Path(__file__).parent / 'preview_old_stop.json').write_text(json.dumps({'stopped_owned_processes': identities, 'all_exited': True}, indent=2), encoding='utf-8')
print(json.dumps({'stopped': [p.pid for p in gone], 'all_exited': True}))
