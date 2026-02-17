# Quick Start Guide

## What This Does

Automatically manages Tencent Cloud CVM instances based on office hours:
- **Starts** instances at beginning of office hours
- **Stops** instances outside office hours

**Requirement**: Instances must have **BOTH** tags:
- `TaggerAutoOff:YES`
- `TaggerAutoStart:YES`

## 5-Minute Setup

### 1. Build Package
```bash
./deploy.sh
```
Output: `scf-cvm-shutdown.zip` (ready to upload)

### 2. Upload to SCF
- Go to: https://console.cloud.tencent.com/scf/list
- Click "Create Function" → "Upload ZIP"
- Upload `scf-cvm-shutdown.zip`
- Set handler: `index.main_handler`
- Runtime: Python 3.9

### 3. Set Environment Variables
```
OFFICE_HOURS_START=09:00
OFFICE_HOURS_END=18:00
OFFICE_DAYS=0,1,2,3,4
TIMEZONE_OFFSET=8
DRY_RUN=true
```

### 4. Attach IAM Role
Create role with policy from `iam-policy.json`:
- `cvm:DescribeInstances`
- `cvm:StopInstances`
- `cvm:StartInstances`
- `tag:DescribeResourcesByTags`

### 5. Add Timer Trigger
Cron: `0 */30 * * * * *` (every 30 minutes, recommended)

### 6. Tag Your Instances
Instances need **BOTH** tags:
- `TaggerAutoOff: YES`
- `TaggerAutoStart: YES`

Update tc-tagger-function to add both tags automatically.

### 7. Test
- Click "Test" button in SCF console
- Check logs
- Verify `[DRY RUN]` messages
- Set `DRY_RUN=false` for production

## Done!

Your CVMs with both tags will now:
- ✅ Start automatically at 9 AM (office hours begin)
- ✅ Stop automatically at 6 PM (office hours end)
- ✅ Remain stopped on weekends

---

**Full documentation**: See [README.md](README.md)
