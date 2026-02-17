# TC CVM Tag Shutdown - Project Overview

## Project Structure

```
tc-cvm-tag-shutdown/
├── index.py              # Main SCF handler (Python code)
├── requirements.txt      # Python dependencies
├── deploy.sh            # Build script to create deployment package
├── test_local.py        # Local testing script
├── iam-policy.json      # IAM policy for SCF function
├── .env.example         # Example environment variables
├── .gitignore          # Git ignore patterns
├── README.md           # Comprehensive documentation
├── DEPLOYMENT.md       # Step-by-step deployment guide
├── QUICKSTART.md       # 5-minute quick start
└── LICENSE             # GPL-3.0 license
```

## How It Works

```
┌─────────────────────────────────────────────────────────────────┐
│                     Tencent Cloud SCF                            │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │              Timer Trigger (Hourly)                       │  │
│  │                      ↓                                     │  │
│  │         index.main_handler()                              │  │
│  │                      ↓                                     │  │
│  │         Check: Is it office hours?                        │  │
│  │              ↙           ↘                                │  │
│  │          YES              NO                              │  │
│  │           ↓                ↓                              │  │
│  │      Do Nothing    Query Tagged CVMs                     │  │
│  │                           ↓                               │  │
│  │                Tag API: Get all CVMs with                │  │
│  │                TaggerAutoOff:YES                          │  │
│  │                           ↓                               │  │
│  │                CVM API: Check Status                      │  │
│  │                           ↓                               │  │
│  │                Filter: RUNNING instances                  │  │
│  │                           ↓                               │  │
│  │                CVM API: Stop instances                    │  │
│  │                (STOP_CHARGING mode)                       │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

## Integration with tc-tagger-function

```
┌────────────────────────────────────────────────────────────────┐
│                      Complete Workflow                          │
└────────────────────────────────────────────────────────────────┘

  Step 1: CVM Created
      │
      ↓
  ┌──────────────────────────┐
  │   tc-tagger-function     │  ← Monitors CloudAudit logs
  │   (Auto-tags new CVMs)   │
  └──────────────────────────┘
      │
      │  Tags applied:
      │  - TaggerOwner: user@example.com
      │  - TaggerCreated: 2026-02-17
      │  - TaggerAutoOff: YES ←────────── This tag triggers shutdown
      │  - TaggerLifeDays: 1
      │  - TaggerProject: n/a
      │
      ↓
  ┌──────────────────────────┐
  │  CVM Instance Running    │
  │  with TaggerAutoOff:YES  │
  └──────────────────────────┘
      │
      │  During office hours: Runs normally
      │  Outside office hours: ↓
      │
  ┌──────────────────────────┐
  │  tc-cvm-tag-shutdown     │  ← Checks every hour
  │  (This function)         │
  └──────────────────────────┘
      │
      ↓
  ┌──────────────────────────┐
  │  CVM Instance Stopped    │
  │  (No charges)            │
  └──────────────────────────┘
```

## Configuration

### Environment Variables

| Variable | Purpose | Example |
|----------|---------|---------|
| `OFFICE_HOURS_START` | When to start allowing instances to run | `09:00` |
| `OFFICE_HOURS_END` | When to start stopping instances | `18:00` |
| `OFFICE_DAYS` | Which days are office days | `0,1,2,3,4` (Mon-Fri) |
| `TIMEZONE_OFFSET` | UTC offset for your timezone | `8` (Beijing) |
| `REGIONS` | Which regions to check | `ap-beijing,ap-shanghai` |
| `DRY_RUN` | Test mode (no actual stops) | `true`/`false` |

### IAM Permissions Required

```json
{
  "cvm:DescribeInstances",    // Check instance status
  "cvm:StopInstances",        // Stop running instances
  "tag:DescribeResourcesByTags" // Find tagged instances
}
```

## Usage Scenarios

### Scenario 1: Standard Office (Mon-Fri, 9-6)
```bash
OFFICE_HOURS_START=09:00
OFFICE_HOURS_END=18:00
OFFICE_DAYS=0,1,2,3,4
```
**Result**: Instances run 9am-6pm on weekdays, stopped nights & weekends

### Scenario 2: Extended Hours (Mon-Sat, 8-8)
```bash
OFFICE_HOURS_START=08:00
OFFICE_HOURS_END=20:00
OFFICE_DAYS=0,1,2,3,4,5
```
**Result**: Instances run 8am-8pm Mon-Sat, stopped Sunday & nights

### Scenario 3: Weekend Shutdown Only
```bash
OFFICE_HOURS_START=00:00
OFFICE_HOURS_END=23:59
OFFICE_DAYS=0,1,2,3,4
```
**Result**: Instances run 24/7 on weekdays, stopped weekends

## Key Features

### ✅ Cost Optimization
- **STOP_CHARGING mode**: Stops billing for compute when instance is off
- **Selective**: Only affects tagged instances
- **Flexible schedule**: Matches your actual usage patterns

### ✅ Safety Features
- **Dry run mode**: Test without affecting instances
- **Graceful shutdown**: No force stop (data safe)
- **Office hours check**: Never stops during work hours
- **Per-region processing**: Handles multi-region setups

### ✅ Monitoring & Logging
- **Detailed logs**: Every action logged in SCF
- **CloudAudit integration**: All API calls audited
- **Status reporting**: Clear success/failure counts
- **Error handling**: Graceful failures, doesn't crash

## Cost Savings Example

Assuming:
- 10 development CVM instances
- Standard instance: ¥0.50/hour
- Working hours: 9am-6pm, Mon-Fri (45 hours/week)
- Total hours: 168 hours/week

**Without auto-shutdown:**
- 10 instances × 168 hours × ¥0.50 = **¥840/week**
- Monthly: **¥3,360**

**With auto-shutdown:**
- 10 instances × 45 hours × ¥0.50 = **¥225/week**
- Monthly: **¥900**

**Savings: ¥2,460/month (73% reduction!)**

## Development & Testing

### Local Testing
```bash
# Set credentials
export TENCENTCLOUD_SECRET_ID=your_id
export TENCENTCLOUD_SECRET_KEY=your_key
export DRY_RUN=true

# Run test
python3 test_local.py
```

### Build Package
```bash
./deploy.sh
# Creates: scf-cvm-shutdown.zip
```

### Deploy to SCF
1. Upload ZIP to SCF console
2. Configure environment variables
3. Attach IAM role
4. Add timer trigger
5. Test with DRY_RUN=true
6. Enable with DRY_RUN=false

## Maintenance

### Regular Checks
- ✅ Review logs weekly
- ✅ Verify instance shutdown patterns
- ✅ Check CloudAudit for anomalies
- ✅ Update dependencies periodically

### Troubleshooting
1. **Check logs first** - Most issues visible in logs
2. **Verify tags** - Ensure exact match: `TaggerAutoOff:YES`
3. **Test timezone** - Log shows interpreted current time
4. **Check permissions** - IAM role must have all 3 permissions

## Security

- ✅ Uses CAM roles (no hardcoded credentials)
- ✅ Minimal permissions (least privilege)
- ✅ CloudAudit logging enabled
- ✅ No data access (only instance control)
- ✅ Code is open source (auditable)

## Limitations

- Only works with tagged instances (by design)
- Requires instances to already have `TaggerAutoOff:YES` tag
- Does not start instances (only stops them)
- Timezone based on UTC offset (not system timezone)
- Timer trigger has 1-minute minimum granularity

## Future Enhancements

Potential improvements:
- [ ] Companion function to auto-start instances during office hours
- [ ] Support for multiple tag keys/values
- [ ] Email notifications when instances are stopped
- [ ] Dashboard showing shutdown statistics
- [ ] Integration with cost explorer API
- [ ] Support for other resource types (not just CVM)

## Technical Details

### Dependencies
- `tencentcloud-sdk-python>=3.0.110` - Tencent Cloud SDK
- `python-dateutil>=2.9.0` - Date/time handling
- `requests==2.31.0` - HTTP client
- `urllib3<2.0` - URL handling

### Runtime
- **Language**: Python 3.9
- **Memory**: 512 MB (recommended)
- **Timeout**: 300 seconds (recommended)
- **Handler**: `index.main_handler`

### APIs Used
- Tag API: `DescribeResourcesByTags`
- CVM API: `DescribeInstances`, `StopInstances`

## License

GPL-3.0 (same as tc-tagger-function)

## Credits

Inspired by and designed to work with:
- [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function)

## Support

- 📖 Documentation: README.md, DEPLOYMENT.md
- 🚀 Quick Start: QUICKSTART.md
- 🧪 Testing: test_local.py
- 📋 IAM Policy: iam-policy.json
- 🔧 Configuration: .env.example
