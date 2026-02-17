# Changelog

## Version 2.0.0 - Two-Tag Auto-Management System

### Major Changes

#### ✨ New Features
- **Auto-Start Capability**: Instances now automatically START at beginning of office hours
- **Two-Tag System**: Requires BOTH tags for any action:
  - `TaggerAutoOff:YES` - Required for auto-stop
  - `TaggerAutoStart:YES` - Required for auto-start
- **Bidirectional Management**: Function now both starts AND stops instances based on time

#### 🔄 Behavior Changes
- **Previous**: Only stopped instances outside office hours
- **Now**: 
  - IN office hours → Starts stopped instances with both tags
  - OUTSIDE office hours → Stops running instances with both tags
  - Instances without BOTH tags → No action taken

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

⚠️ **Important**: Instances will NO LONGER be managed unless they have BOTH tags:
- `TaggerAutoOff:YES`
- `TaggerAutoStart:YES`

Instances with only one tag will be ignored.

---

## Version 1.0.0 - Initial Release

### Features
- Auto-stop instances outside office hours
- Single tag system (`TaggerAutoOff:YES`)
- Multi-region support
- Configurable office hours and timezone
- Dry-run mode for testing
- CAM role support
