"""Cooperative user stop checked between complete objective evaluations."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
class UserRequestedStop(Exception):pass
def reason(path=None):
    p=Path(path) if path is not None else ROOT/'control/stop_request.json'
    if not p.exists():return None
    q=json.loads(p.read_text(encoding='utf-8'))
    if q.get('stop_requested') is True:return str(q.get('reason') or 'USER_REQUESTED_STOP')
    return None
def check(path=None):
    why=reason(path)
    if why:raise UserRequestedStop(why)
