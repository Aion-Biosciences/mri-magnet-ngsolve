import datetime,json,pathlib
r=pathlib.Path(__file__).resolve().parent
link=pathlib.Path.home()/'.local/bin/python3.11'
target=r/'python-bin/python3.11'
assert link.is_symlink()
resolved=link.resolve(strict=True)
assert resolved.is_relative_to((r/'python').resolve()) and resolved==(r/'env/bin/python').resolve()
assert not target.exists() and not target.is_symlink()
target.parent.mkdir(exist_ok=True)
link.rename(target)
(r/'python_isolation_note.json').write_text(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),action='Moved only the uv-created symlink into the isolated benchmark directory',previous_link=str(link),current_link=str(target),resolved_interpreter=str(resolved),system_python_unchanged='/usr/bin/python3',shell_PATH_unchanged=True),indent=2))
print('Isolated uv-created Python link; system Python and running interpreter unchanged.')
