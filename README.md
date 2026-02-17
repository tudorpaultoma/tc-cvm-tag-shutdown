# TC CVM Tag Auto-Management

Automatically manages Tencent Cloud CVM instances based on tags and office hours:
- **Starts** instances at the beginning of office hours
- **Stops** instances outside office hours

## Overview

This Serverless Cloud Function (SCF) works in conjunction with the [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function) to manage CVM lifecycle based on a **two-tag system**:

- **TaggerAutoOff:YES** - Instance will be stopped outside office hours
- **TaggerAutoStart:YES** - Instance will be started at beginning of office hours

**BOTH tags must be present** for any action to be taken. Instances without both tags are never affected.

## Features

- ✅ **Automatic Start & Stop**: Manages instances based on office hours
- ✅ **Two-Tag System**: Only affects instances with BOTH required tags
- ✅ **Multi-Region Support**: Can process instances across multiple regions
- ✅ **Configurable Schedule**: Flexible office hours and days configuration
- ✅ **Timezone Support**: Configurable timezone offset
- ✅ **Stop Charging**: Uses `STOP_CHARGING` mode to stop billing when instance is stopped
- ✅ **Dry Run Mode**: Test without actually affecting instances
- ✅ **CAM Role Support**: Automatic authentication when running in SCF

## How It Works

### Two-Tag System

| TaggerAutoOff | TaggerAutoStart | Behavior |
|---------------|-----------------|----------|
| ✅ YES | ✅ YES | **Fully managed**: Auto-start during office hours, auto-stop outside |
| ✅ YES | ❌ (missing) | **No action**: Both tags required |
| ❌ (missing) | ✅ YES | **No action**: Both tags required |
| ❌ (missing) | ❌ (missing) | **No action**: Instance not managed |

### Workflow

1. Function is triggered on a schedule (e.g., every 15-30 minutes via Timer trigger)
2. Checks if current time is within configured office hours
3. Queries all CVM instances across configured regions with **BOTH** tags
4. Based on time:
   - **IN office hours**: Starts all stopped instances
   - **OUTSIDE office hours**: Stops all running instances

## Prerequisites

1. Python 3.9 or higher (for local testing)
2. pip3 for installing dependencies
3. Tencent Cloud account with CVM and SCF access
4. CVMs already tagged with `TaggerAutoOff:YES` (e.g., by tc-tagger-function)

## Quick Start

### 1. Build the Package

```bash
./deploy.sh
```

This creates `scf-cvm-shutdown.zip` with all dependencies included.

### 2. Deploy to SCF

1. Go to [Tencent Cloud SCF Console](https://console.cloud.tencent.com/scf)
2. Click "Create Function" → "Upload ZIP"
3. Upload `scf-cvm-shutdown.zip`
4. Configure:
   - **Function name**: `cvm-tag-shutdown`
   - **Runtime**: Python 3.9
   - **Handler**: `index.main_handler`
   - **Memory**: 512 MB (recommended)
   - **Timeout**: 300 seconds (recommended)

### 3. Configure Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OFFICE_HOURS_START` | No | `09:00` | Office hours start time (HH:MM format) |
| `OFFICE_HOURS_END` | No | `18:00` | Office hours end time (HH:MM format) |
| `OFFICE_DAYS` | No | `0,1,2,3,4` | Office days (0=Monday, 6=Sunday) |
| `TIMEZONE_OFFSET` | No | `8` | Hours offset from UTC (8 for Beijing/Shanghai) |
| `REGIONS` | No | Auto-detect | Comma-separated list of regions (e.g., `ap-beijing,ap-shanghai`) |
| `DRY_RUN` | No | `false` | Set to `true` to test without stopping instances |
| `TENCENTCLOUD_SECRET_ID` | No | - | Secret ID (only for local testing, use CAM role in SCF) |
| `TENCENTCLOUD_SECRET_KEY` | No | - | Secret Key (only for local testing, use CAM role in SCF) |

### 4. Attach IAM Role

Create a CAM role with the following permissions and attach it to the SCF function:

```json
{
  "version": "2.0",
  "statement": [
    {
      "effect": "allow",
      "action": [
        "cvm:DescribeInstances",
        "cvm:StopInstances",
        "cvm:StartInstances"
      ],
      "resource": "*"
    },
    {
      "effect": "allow",
      "action": [
        "tag:DescribeResourcesByTags"
      ],
      "resource": "*"
    }
  ]
}
```

### 5. Configure Timer Trigger

Add a Timer trigger with cron expression:

- **Every 30 minutes**: `0 */30 * * * * *` (recommended)
- **Every 15 minutes**: `0 */15 * * * * *`
- **Every hour**: `0 * * * * * *`

**Note**: More frequent checks ensure instances start/stop closer to configured times.

## Configuration Examples

### Example 1: Standard Office Hours (9 AM - 6 PM, Weekdays)

```bash
OFFICE_HOURS_START=09:00
OFFICE_HOURS_END=18:00
OFFICE_DAYS=0,1,2,3,4
TIMEZONE_OFFSET=8
```

**Behavior**:
- 9:00 AM Mon-Fri: Instances with both tags start automatically
- 6:00 PM Mon-Fri: Instances with both tags stop automatically
- Weekends: Instances remain stopped

### Example 2: Extended Hours (8 AM - 8 PM, Mon-Sat)

```bash
OFFICE_HOURS_START=08:00
OFFICE_HOURS_END=20:00
OFFICE_DAYS=0,1,2,3,4,5
TIMEZONE_OFFSET=8
```

**Behavior**:
- 8:00 AM Mon-Sat: Auto-start
- 8:00 PM Mon-Sat: Auto-stop
- Sunday: Instances remain stopped

### Example 3: Specific Regions Only

```bash
REGIONS=ap-beijing,ap-shanghai,ap-guangzhou
```

### Example 4: Dry Run for Testing

```bash
DRY_RUN=true
```

## Tag Management

### Setting Tags on CVM Instances

You have two options:

#### Option 1: Automatic via tc-tagger-function (Recommended)

Update [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function) to add both tags:

```python
# In tc-tagger-function, modify the tag list:
tags = [
    {"TagKey": "TaggerOwner", "TagValue": owner},
    {"TagKey": "TaggerCreated", "TagValue": today},
    {"TagKey": "TaggerAutoOff", "TagValue": "YES"},
    {"TagKey": "TaggerAutoStart", "TagValue": "YES"},  # Add this line
    {"TagKey": "TaggerProject", "TagValue": "n/a"}
]
```

#### Option 2: Manual via Console or CLI

**Via Console:**
1. Go to CVM Console
2. Select instance
3. Click "Edit Tags"
4. Add both tags:
   - Key: `TaggerAutoOff`, Value: `YES`
   - Key: `TaggerAutoStart`, Value: `YES`

**Via CLI:**
```bash
tccli tag TagResources \
  --Resource "qcs::cvm:ap-beijing:uin/123456:instance/ins-xxxxx" \
  --Tags '[
    {"TagKey":"TaggerAutoOff","TagValue":"YES"},
    {"TagKey":"TaggerAutoStart","TagValue":"YES"}
  ]'
```

## Local Testing

1. Install dependencies:

```bash
pip3 install -r requirements.txt
```

2. Set environment variables:

```bash
export TENCENTCLOUD_SECRET_ID=your_secret_id
export TENCENTCLOUD_SECRET_KEY=your_secret_key
export DRY_RUN=true
export OFFICE_HOURS_START=09:00
export OFFICE_HOURS_END=18:00
```

3. Run the script:

```bash
python3 index.py
```

## Monitoring

The function logs detailed information about its operations:

- Current time and office hours status
- Action being taken (start or stop)
- Instances found in each region with both tags
- Status of each instance (RUNNING, STOPPED, etc.)
- Start/stop operations performed
- Any errors encountered

Check logs in the SCF console under "Log Query".

## Cost Optimization

This function helps reduce costs by:

1. **Automatic Management**: No manual intervention needed
2. **Stop Charging Mode**: Instances are stopped with `STOP_CHARGING` mode
3. **Flexible Schedule**: Can be tuned to your actual work hours
4. **Multi-Region**: Manages instances across all your regions
5. **Ready When Needed**: Instances automatically start when office hours begin

## Integration with tc-tagger-function

This function works seamlessly with [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function):

1. **Update tc-tagger-function** to add both tags (`TaggerAutoOff:YES` and `TaggerAutoStart:YES`) to new CVMs
2. Deploy this function to manage tagged instances
3. **Automatic lifecycle**:
   - New CVMs are created and tagged
   - At 9 AM (office start): Tagged instances start automatically
   - During work hours: Instances run normally
   - At 6 PM (office end): Tagged instances stop automatically
   - Overnight/weekends: Instances remain stopped, saving costs

## Troubleshooting

### Instances Not Being Started/Stopped

1. Check logs to verify the function is running
2. Verify instances have **BOTH** tags: `TaggerAutoOff:YES` AND `TaggerAutoStart:YES`
3. Check that current time matches expected behavior (in/out of office hours)
4. Verify IAM role has required permissions
5. Check if instances are in configured regions

### Permission Errors

Ensure the CAM role has:
- `cvm:DescribeInstances`
- `cvm:StopInstances`
- `cvm:StartInstances`
- `tag:DescribeResourcesByTags`

### Timezone Issues

The default timezone offset is 8 (Beijing/Shanghai/Hong Kong). Adjust `TIMEZONE_OFFSET` if you're in a different timezone:

- UTC+8 (Beijing): `8`
- UTC+9 (Tokyo): `9`
- UTC+0 (UTC/London): `0`
- UTC-5 (New York): `-5`

## Security Considerations

1. **Use CAM Roles**: When deploying to SCF, use CAM roles instead of hardcoded credentials
2. **Least Privilege**: Only grant necessary permissions (DescribeInstances, StopInstances, DescribeResourcesByTags)
3. **Test with Dry Run**: Always test with `DRY_RUN=true` first
4. **Audit Logs**: Monitor CloudAudit logs for shutdown operations

## License

Same as tc-tagger-function: GPL-3.0

## Related Projects

- [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function) - Automatically tags new CVM instances
