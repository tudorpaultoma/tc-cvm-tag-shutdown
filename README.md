# TC CVM Tag Auto-Management

Automatically manages Tencent Cloud CVM instances based on tags and office hours:
- **Stops** instances outside office hours
- **Starts** instances at beginning of office hours (opt-in)
- **Terminates** expired instances (TTL) with safety checks
- **Disables auto-renewal** for prepaid instances that cannot be terminated

Part of the TC resource management suite:

| Tool | Purpose | Trigger |
|------|---------|---------|
| [tc-tagger-function](https://github.com/tudorpaultoma/tc-tagger-function) | Tag new resources on creation | COS (CloudAudit) |
| [tc-tag-enforcer](https://github.com/tudorpaultoma/tc-tag-enforcer) | Enforce tags on existing resources | Timer |
| [tc-resource-cleaner](https://github.com/tudorpaultoma/tc-resource-cleaner) | Delete expired resources | Timer |
| **tc-cvm-tag-shutdown** (this) | Auto-stop/start/terminate CVMs | Timer |
| [tc-resource-reporter](https://github.com/tudorpaultoma/tc-resource-reporter) | Daily resource dashboard | Timer |

## Features

- ✅ **Auto Start & Stop** based on office hours
- ✅ **TTL Cleanup** with three-gate safety (CanDelete + Project + TTL)
- ✅ **Prepaid Handling** — disables auto-renewal when termination fails
- ✅ **Multi-Region** — all 22 Tencent Cloud regions
- ✅ **Stop Charging** mode to stop billing
- ✅ **Dry Run** mode for testing
- ✅ **CAM Role** support for SCF

## Tag System

### Start/Stop Tags

| TaggerAutoOff | TaggerAutoStart | Stop | Start |
|---------------|-----------------|------|-------|
| YES | YES | ✅ Stops outside hours | ✅ Starts during hours |
| YES | NO/missing | ✅ Stops outside hours | Manual only |
| missing | any | No action | No action |

### TTL Deletion Tags

Instances are terminated **only when ALL three conditions are met**:

| Tag | Required Value | Purpose |
|-----|---------------|---------|
| `TaggerCanDelete` | `YES` | Deletion gate — must be explicitly enabled |
| `TaggerProject` | `n/a` | Project gate — active projects are protected |
| `TaggerTTL` + `TaggerCreated` | expired | Age must exceed TTL days |

If `TaggerCanDelete` is `NO` or missing, or `TaggerProject` is anything other than `n/a`, the instance is **never deleted** regardless of TTL.

For prepaid instances that cannot be terminated via API, auto-renewal is automatically disabled.

## Quick Start

### 1. Build Deployment Package

```bash
chmod +x build_scf.sh
./build_scf.sh
```

Output: `tc-cvm-tag-shutdown.zip`

### 2. Deploy to SCF

| Setting | Value |
|---------|-------|
| Runtime | Python 3.9 |
| Handler | `index.main_handler` |
| Memory | 256 MB |
| Timeout | 300 seconds |

Upload `tc-cvm-tag-shutdown.zip`.

### 3. Configure Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OFFICE_HOURS_START` | No | `09:00` | Start time (HH:MM) |
| `OFFICE_HOURS_END` | No | `18:00` | End time (HH:MM) |
| `OFFICE_DAYS` | No | `0,1,2,3,4` | Weekdays (0=Mon, 6=Sun) |
| `TIMEZONE_OFFSET` | No | `8` | Hours from UTC |
| `REGIONS` | No | all 22 | Comma-separated region list |
| `DRY_RUN` | No | `false` | Set `true` for testing |

### 4. Attach IAM Role

Attach `iam-policy.json` to the SCF execution role:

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
        "cvm:TerminateInstances",
        "cvm:ModifyInstancesRenewFlag"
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

### 5. Set Timer Trigger

Recommended: every 30 minutes — `0 */30 * * * * *`

## Project Structure

```
tc-cvm-tag-shutdown/
├── index.py              # SCF handler
├── build_scf.sh          # Build deployment zip
├── requirements.txt      # Python dependencies
├── iam-policy.json       # IAM policy
├── deploy.sh             # Legacy build script
├── CHANGELOG.md
├── README.md
└── LICENSE
```

## Local Testing

```bash
pip3 install -r requirements.txt
export TENCENTCLOUD_SECRET_ID=your_id
export TENCENTCLOUD_SECRET_KEY=your_key
export DRY_RUN=true
python3 index.py
```

## License

GPL-3.0
