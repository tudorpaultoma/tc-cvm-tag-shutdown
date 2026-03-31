# Quick Start Guide

## What This Does

Automatically manages Tencent Cloud CVM instances based on tags and office hours:
- **Stops** instances outside office hours (`TaggerAutoOff:YES`)
- **Starts** instances during office hours (`TaggerAutoOff:YES` + `TaggerAutoStart:YES`)
- **Terminates** expired instances (`TaggerCanDelete:YES` + `TaggerProject:n/a` + TTL expired)
- **Disables auto-renewal** for prepaid instances that can't be terminated

## 5-Minute Setup

### 1. Build Package
```bash
chmod +x build_scf.sh
./build_scf.sh
```
Output: `tc-cvm-tag-shutdown.zip`

### 2. Upload to SCF
- Go to: https://console.cloud.tencent.com/scf/list
- Create Function → Upload ZIP → `tc-cvm-tag-shutdown.zip`
- Handler: `index.main_handler`
- Runtime: Python 3.9, Memory: 256 MB, Timeout: 300s

### 3. Set Environment Variables
```
OFFICE_HOURS_START=09:00
OFFICE_HOURS_END=18:00
OFFICE_DAYS=0,1,2,3,4
TIMEZONE_OFFSET=8
DRY_RUN=true
```

### 4. Attach IAM Role
Create role with policy from `iam-policy.json`.

### 5. Add Timer Trigger
Cron: `0 */30 * * * * *` (every 30 minutes)

### 6. Test
- Click "Test" in SCF console
- Check logs for `[DRY RUN]` messages
- Set `DRY_RUN=false` for production

## Done!

Your tagged CVMs will now be automatically managed based on office hours and TTL.

---

**Full documentation**: See [README.md](README.md)
