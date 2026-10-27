#!/bin/bash
printf '\n=== UTC ===\n'
date -u +%FT%TZ
printf '\n=== Conda hardlink and cache accounting, metadata only ===\n'
nice -n 19 /home/ec2-user/anaconda3/bin/python -B - <<'PY'
import os,stat,json,datetime
root='/home/ec2-user/anaconda3';cache=root+'/pkgs'
inodes={};errors=[];archives=[]
def onerror(e):errors.append({'path':e.filename,'error':str(e)})
for directory,dirs,files in os.walk(root,onerror=onerror,followlinks=False):
    for name in files:
        path=os.path.join(directory,name)
        try:s=os.lstat(path)
        except OSError as e:errors.append({'path':path,'error':str(e)});continue
        key=(s.st_dev,s.st_ino)
        row=inodes.setdefault(key,{'blocks_bytes':s.st_blocks*512,'size':s.st_size,'pkgs':False,'environment':False,'links':s.st_nlink})
        row['pkgs' if path.startswith(cache+'/') else 'environment']=True
        if directory==cache and (name.endswith('.conda') or name.endswith('.tar.bz2')):
            archives.append({'name':name,'bytes':s.st_size,'allocated_bytes':s.st_blocks*512,'mtime_utc':datetime.datetime.fromtimestamp(s.st_mtime,datetime.timezone.utc).isoformat()})
totals={'unique_allocated_file_bytes':sum(r['blocks_bytes'] for r in inodes.values()),
    'shared_pkgs_and_environment_bytes':sum(r['blocks_bytes'] for r in inodes.values() if r['pkgs'] and r['environment']),
    'pkgs_only_file_bytes':sum(r['blocks_bytes'] for r in inodes.values() if r['pkgs'] and not r['environment']),
    'environment_only_file_bytes':sum(r['blocks_bytes'] for r in inodes.values() if r['environment'] and not r['pkgs']),
    'package_archives_count':len(archives),'package_archives_allocated_bytes':sum(a['allocated_bytes'] for a in archives),
    'largest_archives':sorted(archives,key=lambda a:a['allocated_bytes'],reverse=True)[:5],
    'errors':errors,'caveat':'Metadata accounting, not deletion approval; package-only files may be targets of symlinks or needed for recovery. Directories not included in these file totals.'}
print(json.dumps(totals))
PY
printf '\n=== Other home directory sizes ===\n'
sudo -n nice -n 19 du -x -B1 --max-depth=1 /home
printf '\n=== Deleted-open regular files on root filesystem, metadata only ===\n'
sudo -n nice -n 19 /home/ec2-user/anaconda3/bin/python -B - <<'PY'
import os,stat,json
dev=os.stat('/').st_dev;found={};errors=0
for pid in os.listdir('/proc'):
    if not pid.isdigit():continue
    try:fdnames=os.listdir('/proc/'+pid+'/fd')
    except (FileNotFoundError,PermissionError):continue
    for fd in fdnames:
        p='/proc/'+pid+'/fd/'+fd
        try:
            s=os.stat(p)
            if stat.S_ISREG(s.st_mode) and s.st_dev==dev and s.st_nlink==0:
                key=(s.st_dev,s.st_ino)
                found[key]={'pid':int(pid),'bytes':s.st_size,'allocated_bytes':s.st_blocks*512,'target':os.readlink(p)}
        except FileNotFoundError:pass
        except PermissionError:errors+=1
print(json.dumps({'deleted_open_root_file_count':len(found),'allocated_bytes':sum(r['allocated_bytes'] for r in found.values()),'largest':sorted(found.values(),key=lambda r:r['allocated_bytes'],reverse=True)[:5],'permission_errors':errors}))
PY
printf '\n=== Final free bytes ===\n'
df -B1 -T /
exit 0
