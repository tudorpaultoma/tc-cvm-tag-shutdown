# Deployment Guide for TC CVM Tag Shutdown

This guide provides step-by-step instructions for deploying the CVM Tag Shutdown function to Tencent Cloud SCF.

## Prerequisites

- Tencent Cloud account with admin or appropriate permissions
- Access to CVM, SCF, and CAM services
- CVMs already tagged with `TaggerAutoOff:YES` (typically by tc-tagger-function)
- Python 3.9+ and pip3 installed locally (for building the package)

## Step 1: Build the Deployment Package

On your local machine:

```bash
# Clone or download this repository
cd tc-cvm-tag-shutdown

# Make the deploy script executable
chmod +x deploy.sh

# Run the build script
./deploy.sh
```

This creates `scf-cvm-shutdown.zip` containing:
- `index.py` (main handler)
- All required Python dependencies
- Ready to upload to SCF

## Step 2: Create CAM Role for SCF

1. Go to [CAM Console](https://console.cloud.tencent.com/cam/role)
2. Click "Create Role"
3. Select "Tencent Cloud Product Service"
4. Select "Serverless Cloud Function (SCF)"
5. Click "Next"
6. Click "Create Custom Policy"
7. Paste the policy from `iam-policy.json`:

```json
{
  "version": "2.0",
  "statement": [
    {
      "effect": "allow",
      "action": [
        "cvm:DescribeInstances",
        "cvm:StopInstances"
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

8. Name the policy: `CVMTagShutdownPolicy`
9. Attach the policy to the role
10. Name the role: `SCF_CVMTagShutdownRole`
11. Click "Complete"

## Step 3: Create SCF Function

1. Go to [SCF Console](https://console.cloud.tencent.com/scf/list)
2. Click "Create Function"
3. Select "Upload ZIP Package"
4. Configure:

   **Basic Information:**
   - Function Name: `cvm-tag-shutdown`
   - Region: Choose your primary region (e.g., Guangzhou)
   - Runtime: `Python 3.9`
   
   **Function Code:**
   - Upload Method: `Local ZIP`
   - Upload File: Select `scf-cvm-shutdown.zip`
   
   **Advanced Configuration:**
   - Execution Method: `index.main_handler`
   - Memory: `512 MB`
   - Timeout: `300 seconds`
   - Execution Role: Select `SCF_CVMTagShutdownRole` (created in Step 2)

5. Click "Complete"

## Step 4: Configure Environment Variables

In the SCF function configuration:

1. Click "Function Configuration" tab
2. Click "Edit"
3. Scroll to "Environment Variables"
4. Add the following variables:

### Required Variables (or use defaults)

| Key | Value | Description |
|-----|-------|-------------|
| `OFFICE_HOURS_START` | `09:00` | Start of office hours (HH:MM) |
| `OFFICE_HOURS_END` | `18:00` | End of office hours (HH:MM) |
| `OFFICE_DAYS` | `0,1,2,3,4` | Office days (0=Mon, 6=Sun) |
| `TIMEZONE_OFFSET` | `8` | UTC offset (8 for Beijing) |

### Optional Variables

| Key | Value | Description |
|-----|-------|-------------|
| `REGIONS` | `ap-beijing,ap-shanghai` | Specific regions (default: all common regions) |
| `DRY_RUN` | `true` | Test mode (set to `false` for production) |

**Important**: Start with `DRY_RUN=true` for testing!

5. Click "Save"

## Step 5: Configure Timer Trigger

1. In the SCF function, click "Trigger Management" tab
2. Click "Create Trigger"
3. Configure:
   - Trigger Type: `Timer Trigger`
   - Trigger Name: `hourly-check`
   - Trigger Cycle: `Custom`
   - Cron Expression: `0 * * * * * *` (every hour)
   - Enable: `Yes`

4. Click "Submit"

### Cron Expression Examples

- Every hour: `0 * * * * * *`
- Every 30 minutes: `0 */30 * * * * *`
- Every 15 minutes: `0 */15 * * * * *`
- Every hour during work days 9-18: `0 * 9-18 * * 1-5 *`

**Note**: More frequent checks = more function invocations = slightly higher cost (but minimal)

## Step 6: Test the Function

### Initial Test (Dry Run)

1. Ensure `DRY_RUN=true` is set
2. Click "Test" button in the function console
3. Use default test template or create custom:

```json
{
  "Type": "Timer",
  "TriggerName": "test-trigger",
  "Time": "2026-02-17T15:00:00Z"
}
```

4. Click "Test"
5. Check the logs:
   - Should show office hours check
   - Should list found instances
   - Should show "[DRY RUN]" messages
   - Should NOT actually stop instances

### Production Test

1. Set `DRY_RUN=false`
2. Wait for office hours to end (or temporarily adjust `OFFICE_HOURS_END`)
3. Trigger the function manually or wait for timer
4. Verify in CVM console that tagged instances are stopped

## Step 7: Monitor and Verify

### Check Function Logs

1. Go to function "Log Query" tab
2. Look for:
   - "Outside office hours - proceeding with shutdown"
   - List of regions and instances processed
   - "Successfully initiated stop for X instances"
   - Any errors or warnings

### Verify CVM Status

1. Go to [CVM Console](https://console.cloud.tencent.com/cvm/instance)
2. Filter by tag: `TaggerAutoOff = YES`
3. Verify instances are stopped outside office hours
4. Verify they stay running during office hours

### Check CloudAudit

1. Go to [CloudAudit Console](https://console.cloud.tencent.com/cloudaudit)
2. Search for `StopInstances` events
3. Verify they're triggered by your SCF role

## Troubleshooting

### Issue: Function Times Out

**Solution**: Increase timeout to 300-600 seconds if processing many regions/instances

### Issue: Permission Denied Errors

**Solution**: 
1. Verify CAM role is attached to function
2. Check role has all required permissions
3. Wait a few minutes for permissions to propagate

### Issue: No Instances Found

**Solution**:
1. Verify instances have `TaggerAutoOff:YES` tag (exact case and value)
2. Check instances are in configured regions
3. Look at detailed logs for query results

### Issue: Instances Not Stopping

**Solution**:
1. Verify `DRY_RUN=false`
2. Check current time is outside office hours (look at logs)
3. Verify instances are in "RUNNING" state
4. Check for errors in logs

### Issue: Wrong Timezone

**Solution**:
1. Adjust `TIMEZONE_OFFSET` environment variable
2. Check logs for "Time check" message showing interpreted time
3. Common values: 8 (Beijing), 9 (Tokyo), 0 (UTC), -5 (NY), -8 (LA)

## Cost Estimation

Assuming:
- Function runs every hour (24 times/day)
- Average execution time: 3 seconds
- Memory: 512 MB
- Invocations per month: ~720

**Estimated Cost**: Less than ¥1/month (well within free tier)

Free tier includes:
- 1,000,000 invocations/month
- 400,000 GB-seconds/month

## Maintenance

### Regular Checks

- Review logs weekly for errors
- Verify instance shutdown patterns match expectations
- Check CloudAudit for unauthorized changes

### Updates

To update the function:

```bash
# Make changes to index.py
# Rebuild package
./deploy.sh

# Upload new package in SCF console
# Function Configuration → Function Code → Upload ZIP
```

### Backup

Keep a copy of:
- `index.py` source code
- Environment variable configuration
- IAM policy JSON
- This deployment guide

## Integration with tc-tagger-function

If using [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function):

1. Deploy tc-tagger-function first (tags new CVMs)
2. Wait for some CVMs to be created and tagged
3. Deploy this function (shuts down tagged CVMs)
4. Both functions work together automatically

## Advanced Configuration

### Multi-Account Setup

To manage CVMs across multiple accounts:

1. Set up cross-account CAM roles
2. Modify authentication in `index.py` to support role assumption
3. Configure separate SCF functions per account

### Custom Tag Keys

To use different tag keys (not `TaggerAutoOff`):

1. Edit `index.py`
2. Change `TagKey` in `get_tagged_instances()` function
3. Rebuild and redeploy

### Notification Integration

To get notified when instances are stopped:

1. Add SNS/CMQ integration in `index.py`
2. Send notifications in `stop_instances()` function
3. Configure recipients in environment variables

## Security Best Practices

1. ✅ Use CAM roles, not hardcoded credentials
2. ✅ Apply principle of least privilege (minimal permissions)
3. ✅ Enable CloudAudit logging
4. ✅ Regularly review logs for anomalies
5. ✅ Test changes in dry-run mode first
6. ✅ Document all changes
7. ✅ Restrict who can modify the function

## Support

For issues, questions, or contributions:
- Check logs in SCF console
- Review README.md
- Compare with tc-tagger-function implementation
- Check Tencent Cloud documentation

## Next Steps

After successful deployment:

1. ✅ Monitor for first few days
2. ✅ Adjust office hours if needed
3. ✅ Consider adding auto-start function (companion)
4. ✅ Document your specific configuration
5. ✅ Train team on the system
