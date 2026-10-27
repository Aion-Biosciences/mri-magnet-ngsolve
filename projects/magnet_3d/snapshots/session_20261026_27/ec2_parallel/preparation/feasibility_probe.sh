#!/bin/bash
# Read-only follow-up. No network package operations, sudo, downloads or builds.
export PYTHONDONTWRITEBYTECODE=1
printf '\n=== UTC ===\n'
date -u +%FT%TZ
printf '\n=== Identity and mounts ===\n'
id
findmnt -r -o TARGET,SOURCE,FSTYPE,SIZE,AVAIL
lsblk -b -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT
printf '\n=== Runtime and toolchain executables ===\n'
for exe in docker podman apptainer singularity containerd nerdctl gcc g++ cmake cmake3 make ninja git pkg-config; do
    command -v "$exe" || true
done
printf '\n=== Existing container access ===\n'
rpm -q docker docker-engine docker-ce containerd containerd.io podman apptainer singularity || true
ls -l /var/run/docker.sock /run/podman/podman.sock /run/containerd/containerd.sock 2>/dev/null || true
systemctl list-unit-files --no-pager 2>/dev/null | grep -Ei 'docker|podman|containerd|apptainer|singularity' || true
printf '\n=== Kernel container prerequisites ===\n'
uname -r
cat /proc/cgroups
kernel_cfg="/boot/config-$(uname -r)"
if test -r "$kernel_cfg"; then
    grep -E '^CONFIG_(NAMESPACES|USER_NS|PID_NS|NET_NS|UTS_NS|IPC_NS|CGROUPS|MEMCG|CGROUP_PIDS|CPUSETS|OVERLAY_FS|SECCOMP|SECCOMP_FILTER)=' "$kernel_cfg" || true
fi
if test -r /proc/sys/user/max_user_namespaces; then cat /proc/sys/user/max_user_namespaces; fi
if command -v docker >/dev/null 2>&1; then
    timeout 10 docker version --format '{{json .}}'
    timeout 10 docker info --format 'ServerVersion={{.ServerVersion}} Root={{.DockerRootDir}} Images={{.Images}} Containers={{.Containers}}'
    timeout 10 docker image ls --format '{{.Repository}}:{{.Tag}} {{.Size}}'
fi
if command -v podman >/dev/null 2>&1; then timeout 10 podman --version; fi
if command -v apptainer >/dev/null 2>&1; then timeout 10 apptainer --version; fi
if command -v singularity >/dev/null 2>&1; then timeout 10 singularity --version; fi
printf '\n=== Toolchain versions ===\n'
for exe in gcc g++ cmake cmake3 make ninja git pkg-config; do
    if command -v "$exe" >/dev/null 2>&1; then "$exe" --version | head -1; fi
done
printf '\n=== Available link libraries ===\n'
/sbin/ldconfig -p 2>/dev/null | grep -E 'libstdc\+\+|liblapack|libblas|libopenblas|libGL\.so|libX11|libXmu|libtcl|libtk|libmetis' || true
printf '\n=== Selected existing conda metadata ===\n'
/home/ec2-user/anaconda3/bin/python -B - <<'PY'
from pathlib import Path
import json
root=Path('/home/ec2-user/anaconda3')
names={'python','conda','mkl','mkl-service','numpy','scipy','libgcc-ng','libstdcxx-ng','libgomp','gcc_linux-64','gxx_linux-64','cmake','sysroot_linux-64','ngsolve','netgen','netgen-mesher','tbb','tk','ninja','openmpi','suitesparse'}
for p in sorted((root/'conda-meta').glob('*.json')):
    try:
        d=json.loads(p.read_text())
        if d.get('name') in names:print(json.dumps({k:d.get(k) for k in ['name','version','build','subdir']}))
    except Exception as e: print(json.dumps({'metadata_file':p.name,'error':str(e)}))
print(json.dumps({'existing_envs':[p.name for p in (root/'envs').iterdir() if p.is_dir()]}))
PY
printf '\n=== Persistent storage recheck ===\n'
df -B1 /home
printf '\n=== ec2-user processes ===\n'
ps -u ec2-user -o pid,ppid,pcpu,pmem,rss,etime,comm
exit 0
