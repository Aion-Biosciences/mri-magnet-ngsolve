import datetime,hashlib,psutil,subprocess,time
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert Path('/sys/devices/virtual/dmi/id/board_asset_tag').read_text().strip()=='[EC2_INSTANCE_REDACTED]'
assert json.loads((B/'FINAL_BACKUP_VERIFIED.json').read_text())['remote_members_hash_verified']>80
assert json.loads((B/'COMPUTATION_SUMMARY.json').read_text())['mean_constraints_all_pass']
own={os.getpid()}|{p.pid for p in psutil.Process().parents()};procs=[];denied=0
for p in psutil.process_iter():
 try:
  if p.pid not in own and p.status()!=psutil.STATUS_ZOMBIE:p.cpu_percent();procs.append(p)
 except psutil.NoSuchProcess:pass
 except psutil.AccessDenied:denied+=1
time.sleep(2);jobs=[];heavy=[]
for p in procs:
 try:
  cmd=p.cmdline()
  if any(x.endswith('/run_ec2.py') or x.endswith('/optimization_controller.py') for x in cmd):jobs.append(p.pid)
  if p.cpu_percent()>5 or p.memory_info().rss>256*2**20:heavy.append(dict(PID=p.pid,name=p.name()))
 except psutil.NoSuchProcess:pass
 except psutil.AccessDenied:denied+=1
previous={}
for name in ['ec2_2d_z44_resume_20261026_065226','ec2_2d_z60_20261026_0805','ec2_2d_z60_outer10_inner40_mean40_20261026','ec2_2d_z60_outer10_inner32_mean40_slope01_20261026','ec2_2d_z50_outer10_inner32_mean40_slope01_20261026']:
 mp=B.parent/name/'deliverables_final/FINAL_FILES_SHA256.json';m=json.loads(mp.read_text())
 for n,v in m.items():assert sha(mp.parent/n)==v['sha256'],n
 previous[name]=len(m)
original=json.loads((B/'payload_manifest.json').read_text())
for n,h in original['files'].items():assert sha(B/'template'/n)==h,n
out=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),instance_id='[EC2_INSTANCE_REDACTED]',region='ap-northeast-1',task_complete=True,numerical_jobs=jobs,other_heavy_processes=heavy,locks=[str(p) for p in B.rglob('RUNNING.lock')],access_denied_count=denied,logged_in_sessions=[dict(name=u.name,terminal=u.terminal) for u in psutil.users()],previous_results_hash_verified=previous,original_payload_unchanged=True,EC2_policy='KEEP_RUNNING_PER_LATEST_USER',stop_requested=False)
(B/'FINAL_COMPLETION_KEEP_RUNNING.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
