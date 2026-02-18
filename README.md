# TC CVM Tag Auto-Management

Automatically manages Tencent Cloud CVM instances based on tags and office hours:
- **Stops** instances outside office hours (auto-shutdown)
- **Starts** instances at the beginning of office hours (opt-in auto-start)
- **Terminates** instances that exceed their Time-To-Live (TTL)

## Overview

This Serverless Cloud Function (SCF) works in conjunction with the [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function) to manage CVM lifecycle based on tags:

### Start/Stop Management
- **TaggerAutoOff:YES** - Instance will be stopped outside office hours (required)
- **TaggerAutoStart:YES** - Instance will be started during office hours (optional)

**For stopping:** Only `TaggerAutoOff:YES` is required.  
**For starting:** Both `TaggerAutoOff:YES` AND `TaggerAutoStart:YES` are required.

This allows you to auto-shutdown instances while keeping manual control over starting them.

### TTL (Time-To-Live) Management
- **TaggerTTL:&lt;days&gt;** - Number of days before instance is terminated (no default)
- **TaggerCreated:&lt;date&gt;** - Instance creation date (ISO format or YYYY-MM-DD)

**BOTH TTL tags must be present** for automatic termination. Instances are deleted when age ≥ TTL.

## Features

- ✅ **Automatic Start & Stop**: Manages instances based on office hours
- ✅ **TTL Cleanup**: Automatically terminates expired instances
- ✅ **Two-Tag System**: Only affects instances with BOTH required tags
- ✅ **Multi-Region Support**: Can process instances across all 22 global regions
- ✅ **Configurable Schedule**: Flexible office hours and days configuration
- ✅ **Timezone Support**: Configurable timezone offset
- ✅ **Stop Charging**: Uses `STOP_CHARGING` mode to stop billing when instance is stopped
- ✅ **Dry Run Mode**: Test without actually affecting instances
- ✅ **CAM Role Support**: Automatic authentication when running in SCF

## How It Works

### Start/Stop Tag System

| TaggerAutoOff | TaggerAutoStart | Stop Behavior | Start Behavior |
|---------------|-----------------|---------------|----------------|
| ✅ YES | ✅ YES | **Stops** outside office hours | **Starts** during office hours |
| ✅ YES | ❌ NO (or missing) | **Stops** outside office hours | Manual start only |
| ❌ (missing) | ✅ YES | **No action** | **No action** |
| ❌ (missing) | ❌ (missing) | **No action** | **No action** |

### TTL System (Auto-Termination)

| TaggerTTL | TaggerCreated | Behavior |
|-----------|---------------|----------|
| ✅ 7 | ✅ 2025-02-10 | Instance terminated after 7 days (on 2025-02-17) |
| ✅ 30 | ✅ 2025-01-01T10:00:00Z | Instance terminated after 30 days |
| ✅ 7 | ❌ (missing) | **No action**: Both TTL tags required |
| ❌ (missing) | ✅ 2025-02-10 | **No action**: Both TTL tags required (no default) |
| ❌ (missing) | ❌ (missing) | **No action**: Instance not managed by TTL |

### Workflow

1. Function is triggered on a schedule (e.g., every 30 minutes via Timer trigger)
2. **Start/Stop Phase:**
   - Checks if current time is within configured office hours
   - Queries all CVM instances across configured regions with **BOTH** start/stop tags
   - Based on time:
     - **IN office hours**: Starts all stopped instances
     - **OUTSIDE office hours**: Stops all running instances
3. **TTL Cleanup Phase:**
   - Queries all CVM instances with `TaggerTTL` tag
   - For each instance with both TTL tags:
     - Calculates age: `current_date - TaggerCreated`
     - If `age >= TaggerTTL`: **Terminates instance** (irreversible!)
   - Skips instances missing `TaggerCreated` tag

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
| `REGIONS` | No | All regions (22) | Comma-separated list to limit scope (e.g., `ap-beijing,ap-shanghai`) |
| `DRY_RUN` | No | `false` | Set to `true` to test without affecting instances |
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
        "cvm:StartInstances",
        "cvm:TerminateInstances"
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

**Permissions Explained:**
- `cvm:DescribeInstances` - Query instance status
- `cvm:StopInstances` - Stop running instances
- `cvm:StartInstances` - Start stopped instances
- `cvm:TerminateInstances` - **Delete expired instances (TTL feature)**
- `tag:DescribeResourcesByTags` - Query instances by tags

### 5. Configure Timer Trigger

Add a Timer trigger with cron expression:

**Recommended (outside office hours only):**
- **Every 30 min (18:00-08:00, weekdays)**: `0 */30 1-15 * * 1-5 *` (for UTC+8 Germany winter)
- **Every hour (outside hours)**: `0 0 1-15 * * 1-5 *`

**Alternative (all day):**
- **Every 30 minutes**: `0 */30 * * * * *`
- **Every 15 minutes**: `0 */15 * * * * *`
- **Every hour**: `0 * * * * * *`

**Note**: 
- Running outside office hours only saves execution costs (instances are already running during work hours)
- More frequent checks ensure instances start/stop closer to configured times
- TTL cleanup runs every time regardless of office hours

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

### Example 3: Specific Regions Only (Optional)

By default, the function checks **all 22 Tencent Cloud regions**. To limit scope:

```bash
REGIONS=ap-beijing,ap-shanghai,ap-guangzhou
```

**Available regions:**
- China: `ap-beijing`, `ap-chengdu`, `ap-chongqing`, `ap-guangzhou`, `ap-nanjing`, `ap-shanghai`, `ap-shanghai-fsi`, `ap-shenzhen-fsi`
- Asia Pacific: `ap-bangkok`, `ap-hongkong`, `ap-jakarta`, `ap-mumbai`, `ap-seoul`, `ap-singapore`, `ap-tokyo`
- Europe: `eu-frankfurt`, `eu-moscow`
- North America: `na-ashburn`, `na-siliconvalley`, `na-toronto`
- South America: `sa-saopaulo`

### Example 4: TTL (Auto-Termination) Configuration

**For development/testing instances that should be deleted after 7 days:**

Add these tags to your CVM instances:
```bash
TaggerTTL: 7
TaggerCreated: 2025-02-10
```

**For temporary demo instances (3 days):**
```bash
TaggerTTL: 3
TaggerCreated: 2025-02-15T14:30:00Z
```

**For long-running test environments (30 days):**
```bash
TaggerTTL: 30
TaggerCreated: 2025-01-01
```

**Behavior:**
- Instance age is calculated as `current_date - TaggerCreated`
- When age ≥ TaggerTTL days, instance is **terminated (deleted permanently)**
- ⚠️ **WARNING**: Termination is irreversible! Data cannot be recovered.
- Use `DRY_RUN=true` to test before enabling TTL feature in production

**Recommended Use Cases:**
- Development/testing VMs with automatic cleanup
- Temporary demo environments
- CI/CD ephemeral build agents
- Cost control for forgotten instances

### Example 5: Dry Run for Testing

```bash
DRY_RUN=true
```

## Tag Management

### Setting Tags on CVM Instances

You have two options:

#### Option 1: Automatic via tc-tagger-function (Recommended)

Update [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function) to add all tags:

```python
# In tc-tagger-function, modify the tag list:
tags = [
    {"TagKey": "TaggerOwner", "TagValue": owner},
    {"TagKey": "TaggerCreated", "TagValue": today},  # Used for TTL calculation
    {"TagKey": "TaggerAutoOff", "TagValue": "YES"},
    {"TagKey": "TaggerAutoStart", "TagValue": "YES"},
    {"TagKey": "TaggerTTL", "TagValue": "7"},  # Optional: days until deletion
    {"TagKey": "TaggerProject", "TagValue": "n/a"}
]
```

#### Option 2: Manual via Console or CLI

**Via Console:**
1. Go to CVM Console
2. Select instance
3. Click "Edit Tags"
4. Add required tags:
   - **For start/stop management:**
     - Key: `TaggerAutoOff`, Value: `YES`
     - Key: `TaggerAutoStart`, Value: `YES`
   - **For TTL auto-termination (optional):**
     - Key: `TaggerTTL`, Value: `7` (or desired days)
     - Key: `TaggerCreated`, Value: `2025-02-10` (creation date)

**Via CLI:**
```bash
# Start/Stop management only
tccli tag TagResources \
  --Resource "qcs::cvm:ap-beijing:uin/123456:instance/ins-xxxxx" \
  --Tags '[
    {"TagKey":"TaggerAutoOff","TagValue":"YES"},
    {"TagKey":"TaggerAutoStart","TagValue":"YES"}
  ]'

# With TTL auto-termination
tccli tag TagResources \
  --Resource "qcs::cvm:ap-beijing:uin/123456:instance/ins-xxxxx" \
  --Tags '[
    {"TagKey":"TaggerAutoOff","TagValue":"YES"},
    {"TagKey":"TaggerAutoStart","TagValue":"YES"},
    {"TagKey":"TaggerTTL","TagValue":"7"},
    {"TagKey":"TaggerCreated","TagValue":"2025-02-10"}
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

**Start/Stop Operations:**
- Current time and office hours status
- Action being taken (start or stop)
- Instances found in each region with both tags
- Status of each instance (RUNNING, STOPPED, etc.)
- Start/stop operations performed

**TTL Cleanup Operations:**
- Instances found with TaggerTTL tag
- Age calculation for each instance
- Expiration status (expired vs. active)
- Termination operations performed
- ⚠️ Warnings when instances are terminated

**Error Tracking:**
- Any errors encountered during execution
- Region-specific failures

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
