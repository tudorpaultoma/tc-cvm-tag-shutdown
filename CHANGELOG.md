# Changelog

## Version 2.2.0 - Safety Checks, Auto-Renewal Disable, Build Script

### New Features
- **TTL Deletion Safety Gates**: Instances are only terminated when ALL three conditions are met:
  - `TaggerCanDelete` = `YES` (default: NO — protected)
  - `TaggerProject` = `n/a` (active projects are protected)
  - TTL expired (age ≥ TaggerTTL days)
- **Auto-Renewal Disable**: Prepaid instances that cannot be terminated via API automatically have their auto-renewal flag disabled (`NOTIFY_AND_MANUAL_RENEW`)
- **`build_scf.sh`**: New build script following the tc-resource-reporter pattern (replaces `deploy.sh`)

### Improvements
- **Minimal logging**: Removed verbose output; only actionable logs are printed
- **Compact response JSON**: Removed debug info and per-region stats from response body

### IAM Policy Updates
- Added `cvm:ModifyInstancesRenewFlag` permission

### Bug Fixes
- **Critical**: Fixed TTL deletion ignoring `TaggerCanDelete` and `TaggerProject` tags — instances with `TaggerCanDelete:NO` or active projects were being deleted

---

## Version 2.1.0 - TTL Cleanup and Enhanced Management

### New Features
- **TTL-Based Auto-Termination**: Automatically terminate instances after their lifetime expires
  - `TaggerTTL:<days>` - Number of days before termination
  - `TaggerCreated:<YYYY-MM-DD>` - Instance creation date
  - Both tags required for TTL cleanup to work
- **Improved Tag Detection**: Now queries CVM API directly for complete tag information
- **Enhanced Debugging**: Added detailed time and office hours info to response body
- **Better Resource Filtering**: Filters non-CVM resources (like SSH keys) from instance lists

### Technical Improvements
- Added `get_instance_tags()` function to fetch all tags from CVM API
- Added `get_ttl_instances()` to find instances with TTL tags
- Added `process_ttl_region()` for region-specific TTL cleanup
- Added `is_instance_expired()` to calculate instance age and expiration
- Added `terminate_instances()` function for instance deletion
- Improved logging with timezone-aware timestamps
- Fixed Tag API limitation by using CVM API for complete tag data

### IAM Policy Updates
- Added `cvm:TerminateInstances` permission (required for TTL cleanup)

### Bug Fixes
- Fixed issue where Tag API only returned filtered tags, not all instance tags
- Fixed resource ID extraction to handle non-CVM resources
- Improved office hours detection with better logging

### Breaking Changes
None - all existing functionality remains backward compatible

---

## Version 2.0.0 - Two-Tag Auto-Management System

### Major Changes

#### ✨ New Features
- **Auto-Start Capability**: Instances now automatically START at beginning of office hours
- **Two-Tag System**: Requires BOTH tags for any action:
  - `TaggerAutoOff:YES` - Required for auto-stop
  - `TaggerAutoStart:YES` - Required for auto-start
- **Bidirectional Management**: Function now both starts AND stops instances based on time

#### 🔄 Behavior Changes  
- **For Auto-Stop**: Only `TaggerAutoOff:YES` is required
- **For Auto-Start**: BOTH `TaggerAutoOff:YES` AND `TaggerAutoStart:YES` are required
- **Behavior**:
  - IN office hours → Starts stopped instances with both tags
  - OUTSIDE office hours → Stops running instances with TaggerAutoOff:YES
  - Instances without required tags → No action taken

#### 🔧 Technical Updates
- Added `start_instances()` function
- Added `cvm:StartInstances` IAM permission requirement
- Modified `process_region()` to handle both start and stop operations
- Updated `main_handler()` to always take action (start or stop based on time)
- Updated tag query to require both tags using AND logic

#### 📚 Documentation Updates
- Updated README.md with two-tag system explanation
- Updated QUICKSTART.md with tag requirements
- Updated deploy.sh deployment instructions
- Updated iam-policy.json with StartInstances permission
- Updated all examples to show both-tag requirement

### Migration Guide

If you're upgrading from v1.0:

1. **Update IAM Policy**: Add `cvm:StartInstances` permission
2. **Update tc-tagger-function**: Add `TaggerAutoStart:YES` tag to new instances
3. **Tag Existing Instances**: Add `TaggerAutoStart:YES` to instances you want auto-started
4. **Timer Trigger**: Consider more frequent checks (every 15-30 minutes instead of hourly)

### Breaking Changes

⚠️ **Important Tag Requirements**:
- **For Stop**: Only `TaggerAutoOff:YES` is required
- **For Start**: BOTH `TaggerAutoOff:YES` AND `TaggerAutoStart:YES` are required

If you want instances to only stop (not auto-start), just use `TaggerAutoOff:YES`.

---

## Version 1.0.0 - Initial Release

### Features
- Auto-stop instances outside office hours
- Single tag system (`TaggerAutoOff:YES`)
- Multi-region support
- Configurable office hours and timezone
- Dry-run mode for testing
- CAM role support
