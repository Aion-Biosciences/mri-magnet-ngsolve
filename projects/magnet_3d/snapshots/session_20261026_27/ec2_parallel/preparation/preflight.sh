#!/bin/bash
# Read-only inventory. Do not print credentials, shell startup files or environment secrets.
export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
printf '\n=== UTC ===\n'
date -u +%FT%TZ
printf '\n=== OS and libc ===\n'
cat /etc/os-release
getconf GNU_LIBC_VERSION
uname -r
printf '\n=== CPU ===\n'
lscpu
printf '\n=== CPU mapping ===\n'
lscpu -p=CPU,CORE,SOCKET,NODE
printf '\n=== Memory ===\n'
free -b
printf '\n=== Storage ===\n'
df -B1 -T
lsblk -b -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT
printf '\n=== Load and user jobs ===\n'
uptime
ps -u ec2-user -o pid,ppid,pcpu,pmem,rss,etime,comm
printf '\n=== Dependencies ===\n'
/home/ec2-user/anaconda3/bin/python -B - <<'PY'
import sys, json, importlib.util
from importlib import metadata
print(json.dumps({'executable':sys.executable,'python':sys.version}))
for name in ['ngsolve','netgen','numpy','scipy','psutil','threadpoolctl']:
    try:
        spec=importlib.util.find_spec(name)
        print(json.dumps({'module':name,'found':spec is not None}))
    except Exception as e:
        print(json.dumps({'module':name,'error':str(e)}))
for name in ['ngsolve','netgen-mesher','numpy','scipy','psutil','threadpoolctl','mkl','pip']:
    try: print(json.dumps({'package':name,'version':metadata.version(name)}))
    except metadata.PackageNotFoundError: print(json.dumps({'package':name,'version':None}))
try:
    import numpy
    numpy.show_config()
    import threadpoolctl
    print(json.dumps({'threadpools':threadpoolctl.threadpool_info()}))
except Exception as e: print(json.dumps({'BLAS_probe_error':str(e)}))
PY
printf '\n=== Persistent free bytes at end ===\n'
df -B1 /home
