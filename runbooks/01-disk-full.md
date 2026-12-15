# Runbook: Disk full on a quill-api host

Service: quill-api (Quillstack invoicing API). Owner: platform team.

## Alert

`QuillDiskUsageHigh` fires when the root volume or `/var/lib/quill` is above **85%** for 10 minutes.
`QuillDiskUsageCritical` fires above **95%** and pages the on-call engineer.

## Check what is using the space

1. SSH to the host through the bastion: `ssh -J bastion.quillstack.internal ops@<host>`.
2. Check the mounts: `df -h / /var/lib/quill`.
3. Find the biggest directories: `sudo du -xh --max-depth=2 /var | sort -h | tail -20`.
4. If `df` and `du` disagree by more than a few GB, a process is holding deleted files open.
   Find them with `sudo lsof +L1`. The usual cause is quill-api still writing to a rotated log.
   Restart the service to release them: `sudo systemctl restart quill-api`.

## Safe clean-up steps

Run these in order and re-check `df -h` after each one:

1. Trim the systemd journal: `sudo journalctl --vacuum-size=500M`.
2. Force log rotation for quill-api: `sudo logrotate -f /etc/logrotate.d/quill-api`.
3. Delete old compressed application logs older than 7 days:
   `sudo find /var/log/quill -name '*.gz' -mtime +7 -delete`.
4. Remove old invoice PDF render cache: `sudo find /var/lib/quill/render-cache -mtime +2 -delete`.
   The cache is rebuilt on demand, so this is always safe.

## Never do this

- Never delete anything under `/var/lib/postgresql` or `/var/lib/quill/uploads`. Uploads are
  customer files and are not in the render cache.
- Never truncate `/var/log/quill/audit.log`. It is kept for 400 days for compliance.

## Escalate

If usage is still above 95% after the clean-up steps, page the platform on-call lead and grow the
volume by 50 GB from the DigitalOcean control panel. Volumes can be grown online but not shrunk.
