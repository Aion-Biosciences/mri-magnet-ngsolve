#!/bin/bash
# Requested size-only investigation. Never deletes, modifies, compresses or stops anything.
printf '\n=== UTC ===\n'
date -u +%FT%TZ
printf '\n=== Device and filesystem sizes ===\n'
df -B1 -T /
lsblk -b -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT
printf '\n=== Root one-filesystem allocated usage ===\n'
sudo -n nice -n 19 du -x -B1 --max-depth=1 /
printf '\n=== Home allocated usage ===\n'
nice -n 19 du -x -B1 --max-depth=1 /home/ec2-user
printf '\n=== Anaconda top-level allocated usage ===\n'
nice -n 19 du -x -B1 --max-depth=1 /home/ec2-user/anaconda3
printf '\n=== System directories allocated usage ===\n'
sudo -n nice -n 19 du -x -B1 --max-depth=1 /usr /var /opt /tmp
printf '\n=== Logs and caches allocated usage ===\n'
sudo -n nice -n 19 du -x -B1 --max-depth=2 /var/log /var/cache /tmp
nice -n 19 du -x -B1 --max-depth=2 /home/ec2-user/.cache /home/ec2-user/anaconda3/pkgs
printf '\n=== Large home files: bytes, mtime, path (no contents) ===\n'
nice -n 19 find /home/ec2-user -xdev -type f -size +100M -printf '%s\t%TY-%Tm-%Td %TH:%TM\t%p\n'
printf '\n=== Final filesystem usage ===\n'
df -B1 -T /
exit 0
