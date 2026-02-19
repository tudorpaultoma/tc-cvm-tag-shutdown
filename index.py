#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
TC CVM Tag Auto-Management
Automatically manages CVM instances based on tags and office hours:
- TaggerAutoOff:YES - Instance will be stopped outside office hours (required for stop)
- TaggerAutoStart:YES - Instance will be started at beginning of office hours (optional, requires AutoOff)
- TaggerTTL:<days> - Instance will be terminated after <days> days (requires TaggerCreated)
- TaggerCreated:<date> - Instance creation date for TTL calculation

For stopping: Only TaggerAutoOff:YES is required.
For starting: Both TaggerAutoOff:YES AND TaggerAutoStart:YES are required.
TTL cleanup requires both TaggerTTL and TaggerCreated tags.
"""

import os
import json
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.cvm.v20170312 import cvm_client, models as cvm_models
from tencentcloud.tag.v20180813 import tag_client, models as tag_models

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)


def get_env(key: str, default: str = None, required: bool = False) -> Optional[str]:
    """Get environment variable with optional default and required check."""
    value = os.environ.get(key, default)
    if required and not value:
        raise ValueError(f"Required environment variable {key} is not set")
    return value


def parse_time(time_str: str) -> int:
    """Parse time string in HH:MM format to minutes since midnight."""
    try:
        hour, minute = map(int, time_str.split(':'))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("Invalid time range")
        return hour * 60 + minute
    except Exception as e:
        raise ValueError(f"Invalid time format '{time_str}'. Expected HH:MM format.") from e


def is_office_hours() -> bool:
    """
    Check if current time is within office hours.
    
    Office hours are defined by environment variables:
    - OFFICE_HOURS_START: Start time (HH:MM format, default: 09:00)
    - OFFICE_HOURS_END: End time (HH:MM format, default: 18:00)
    - OFFICE_DAYS: Comma-separated weekdays (0=Monday, 6=Sunday, default: 0,1,2,3,4)
    - TIMEZONE_OFFSET: Hours offset from UTC (default: 8 for Beijing/Shanghai)
    """
    # Get configuration
    start_time = get_env('OFFICE_HOURS_START', '09:00')
    end_time = get_env('OFFICE_HOURS_END', '18:00')
    office_days_str = get_env('OFFICE_DAYS', '0,1,2,3,4')
    tz_offset = int(get_env('TIMEZONE_OFFSET', '8'))
    
    # Log configuration for debugging
    logger.info(f"Office hours config: start={start_time}, end={end_time}, days={office_days_str}, tz_offset={tz_offset}")
    
    # Parse office days
    try:
        office_days = [int(d.strip()) for d in office_days_str.split(',')]
    except ValueError:
        logger.error(f"Invalid OFFICE_DAYS format: {office_days_str}")
        office_days = [0, 1, 2, 3, 4]  # Default to weekdays
    
    # Get current time in configured timezone
    from datetime import timezone, timedelta
    tz = timezone(timedelta(hours=tz_offset))
    now = datetime.now(tz)
    
    # Also log UTC time for reference
    utc_now = datetime.utcnow()
    logger.info(f"Current UTC time: {utc_now.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    logger.info(f"Current local time (UTC{tz_offset:+d}): {now.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Check if today is an office day
    current_day = now.weekday()
    if current_day not in office_days:
        logger.info(f"Not an office day: weekday={current_day} ({now.strftime('%A')}), office_days={office_days}")
        return False
    
    # Check if current time is within office hours
    current_minutes = now.hour * 60 + now.minute
    start_minutes = parse_time(start_time)
    end_minutes = parse_time(end_time)
    
    is_office_time = start_minutes <= current_minutes < end_minutes
    
    logger.info(
        f"Time check: current_time={now.strftime('%H:%M')}, "
        f"office_hours={start_time}-{end_time}, "
        f"is_office_hours={is_office_time}, "
        f"current_minutes={current_minutes}, start={start_minutes}, end={end_minutes}"
    )
    
    return is_office_time


def build_credential() -> credential.Credential:
    """
    Build Tencent Cloud credential.
    
    Supports two authentication methods:
    1. Environment variables: TENCENTCLOUD_SECRET_ID and TENCENTCLOUD_SECRET_KEY
    2. CAM role (when running in SCF) - uses temporary credentials from SCF environment
    """
    secret_id = get_env('TENCENTCLOUD_SECRET_ID')
    secret_key = get_env('TENCENTCLOUD_SECRET_KEY')
    
    if secret_id and secret_key:
        logger.info("Using credential from environment variables")
        return credential.Credential(secret_id, secret_key)
    
    # When running in SCF with CAM role, the temporary credentials are
    # automatically injected into these environment variables by SCF runtime
    scf_secret_id = os.environ.get('TENCENTCLOUD_SECRETID')
    scf_secret_key = os.environ.get('TENCENTCLOUD_SECRETKEY')
    scf_token = os.environ.get('TENCENTCLOUD_SESSIONTOKEN')
    
    if scf_secret_id and scf_secret_key and scf_token:
        logger.info("Using credential from CAM role (SCF temporary credentials)")
        return credential.Credential(scf_secret_id, scf_secret_key, scf_token)
    
    # Fallback error
    raise ValueError(
        "No credentials found. Either set TENCENTCLOUD_SECRET_ID/KEY environment variables "
        "or attach a CAM role to the SCF function."
    )


def get_regions() -> List[str]:
    """
    Get list of regions to check for CVM instances.
    
    Can be configured via REGIONS environment variable (comma-separated).
    If not set, returns all available Tencent Cloud regions.
    """
    regions_str = get_env('REGIONS')
    if regions_str:
        regions = [r.strip() for r in regions_str.split(',') if r.strip()]
        logger.info(f"Using configured regions: {regions}")
        return regions
    
    # Default to all Tencent Cloud regions
    default_regions = [
        # China Mainland
        'ap-beijing',
        'ap-chengdu',
        'ap-chongqing',
        'ap-guangzhou',
        'ap-nanjing',
        'ap-shanghai',
        'ap-shanghai-fsi',
        'ap-shenzhen-fsi',
        # Asia Pacific
        'ap-bangkok',
        'ap-hongkong',
        'ap-jakarta',
        'ap-mumbai',
        'ap-seoul',
        'ap-singapore',
        'ap-tokyo',
        # Europe
        'eu-frankfurt',
        'eu-moscow',
        # North America
        'na-ashburn',
        'na-siliconvalley',
        'na-toronto',
        # South America
        'sa-saopaulo',
    ]
    logger.info(f"Using all Tencent Cloud regions ({len(default_regions)} regions)")
    return default_regions


def get_instances_for_stop(region: str, cred: credential.Credential) -> List[Dict[str, Any]]:
    """
    Get all CVM instances with TaggerAutoOff:YES tag for stopping.
    Only requires TaggerAutoOff:YES - AutoStart value doesn't matter for stopping.
    """
    try:
        # Create tag client
        http_profile = HttpProfile()
        http_profile.endpoint = "tag.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = tag_client.TagClient(cred, "", client_profile)
        
        # Query resources with TaggerAutoOff:YES tag
        req = tag_models.DescribeResourcesByTagsRequest()
        params = {
            "TagFilters": [
                {
                    "TagKey": "TaggerAutoOff",
                    "TagValue": ["YES"]
                }
            ],
            "ResourceRegion": region,
            "ServiceType": "cvm"
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.DescribeResourcesByTags(req)
        result = json.loads(resp.to_json_string())
        
        rows = result.get('Rows', [])
        logger.info(f"Found {len(rows)} instances with TaggerAutoOff:YES in {region}")
        
        return rows
    
    except Exception as e:
        logger.error(f"Error querying instances for stop in {region}: {e}")
        return []


def get_instances_for_start(region: str, cred: credential.Credential) -> List[Dict[str, Any]]:
    """
    Get all CVM instances with both TaggerAutoOff:YES AND TaggerAutoStart:YES tags for starting.
    Requires BOTH tags to auto-start instances.
    """
    try:
        # Create tag client
        http_profile = HttpProfile()
        http_profile.endpoint = "tag.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = tag_client.TagClient(cred, "", client_profile)
        
        # Query resources with both required tags
        req = tag_models.DescribeResourcesByTagsRequest()
        params = {
            "TagFilters": [
                {
                    "TagKey": "TaggerAutoOff",
                    "TagValue": ["YES"]
                },
                {
                    "TagKey": "TaggerAutoStart",
                    "TagValue": ["YES"]
                }
            ],
            "ResourceRegion": region,
            "ServiceType": "cvm"
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.DescribeResourcesByTags(req)
        result = json.loads(resp.to_json_string())
        
        rows = result.get('Rows', [])
        logger.info(f"Found {len(rows)} instances with TaggerAutoOff:YES AND TaggerAutoStart:YES in {region}")
        
        return rows
    
    except Exception as e:
        logger.error(f"Error querying instances for start in {region}: {e}")
        return []





def get_instance_status(instance_ids: List[str], region: str, cred: credential.Credential) -> Dict[str, str]:
    """
    Get current status of CVM instances.
    
    Returns a dict mapping instance_id -> status
    """
    if not instance_ids:
        return {}
    
    try:
        http_profile = HttpProfile()
        http_profile.endpoint = "cvm.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = cvm_client.CvmClient(cred, region, client_profile)
        
        req = cvm_models.DescribeInstancesRequest()
        params = {
            "InstanceIds": instance_ids
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.DescribeInstances(req)
        result = json.loads(resp.to_json_string())
        
        status_map = {}
        for instance in result.get('InstanceSet', []):
            instance_id = instance.get('InstanceId')
            instance_state = instance.get('InstanceState')
            status_map[instance_id] = instance_state
            
        return status_map
    
    except Exception as e:
        logger.error(f"Error getting instance status in {region}: {e}")
        return {}


def stop_instances(instance_ids: List[str], region: str, cred: credential.Credential) -> bool:
    """
    Stop (shutdown) CVM instances.
    
    Returns True if successful, False otherwise.
    """
    if not instance_ids:
        return True
    
    # Check if dry run mode is enabled
    dry_run = get_env('DRY_RUN', 'false').lower() == 'true'
    
    if dry_run:
        logger.info(f"[DRY RUN] Would stop {len(instance_ids)} instances in {region}: {instance_ids}")
        return True
    
    try:
        http_profile = HttpProfile()
        http_profile.endpoint = "cvm.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = cvm_client.CvmClient(cred, region, client_profile)
        
        req = cvm_models.StopInstancesRequest()
        params = {
            "InstanceIds": instance_ids,
            "StoppedMode": "STOP_CHARGING",  # Stop charging when instance is stopped
            "ForceStop": False  # Graceful shutdown
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.StopInstances(req)
        logger.info(f"Successfully initiated stop for {len(instance_ids)} instances in {region}")
        logger.debug(f"Stop response: {resp.to_json_string()}")
        
        return True
    
    except Exception as e:
        logger.error(f"Error stopping instances in {region}: {e}")
        return False


def start_instances(instance_ids: List[str], region: str, cred: credential.Credential) -> bool:
    """
    Start CVM instances.
    
    Returns True if successful, False otherwise.
    """
    if not instance_ids:
        return True
    
    # Check if dry run mode is enabled
    dry_run = get_env('DRY_RUN', 'false').lower() == 'true'
    
    if dry_run:
        logger.info(f"[DRY RUN] Would start {len(instance_ids)} instances in {region}: {instance_ids}")
        return True
    
    try:
        http_profile = HttpProfile()
        http_profile.endpoint = "cvm.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = cvm_client.CvmClient(cred, region, client_profile)
        
        req = cvm_models.StartInstancesRequest()
        params = {
            "InstanceIds": instance_ids
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.StartInstances(req)
        logger.info(f"Successfully initiated start for {len(instance_ids)} instances in {region}")
        logger.debug(f"Start response: {resp.to_json_string()}")
        
        return True
    
    except Exception as e:
        logger.error(f"Error starting instances in {region}: {e}")
        return False


def terminate_instances(instance_ids: List[str], region: str, cred: credential.Credential) -> bool:
    """
    Terminate (delete) CVM instances.
    
    Returns True if successful, False otherwise.
    WARNING: This action is irreversible!
    """
    if not instance_ids:
        return True
    
    # Check if dry run mode is enabled
    dry_run = get_env('DRY_RUN', 'false').lower() == 'true'
    
    if dry_run:
        logger.warning(f"[DRY RUN] Would TERMINATE {len(instance_ids)} instances in {region}: {instance_ids}")
        return True
    
    try:
        http_profile = HttpProfile()
        http_profile.endpoint = "cvm.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = cvm_client.CvmClient(cred, region, client_profile)
        
        req = cvm_models.TerminateInstancesRequest()
        params = {
            "InstanceIds": instance_ids
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.TerminateInstances(req)
        logger.warning(f"Successfully initiated TERMINATION for {len(instance_ids)} instances in {region}")
        logger.debug(f"Terminate response: {resp.to_json_string()}")
        
        return True
    
    except Exception as e:
        logger.error(f"Error terminating instances in {region}: {e}")
        return False


def get_ttl_instances(region: str, cred: credential.Credential) -> List[Dict[str, Any]]:
    """
    Get instances with TaggerTTL tag for deletion check.
    
    Returns list of instances with their tags.
    """
    try:
        http_profile = HttpProfile()
        http_profile.endpoint = "tag.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = tag_client.TagClient(cred, "", client_profile)
        
        req = tag_models.DescribeResourcesByTagsRequest()
        params = {
            "TagFilters": [
                {
                    "TagKey": "TaggerTTL"
                }
            ],
            "ResourceRegion": region,
            "ServiceType": "cvm"
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.DescribeResourcesByTags(req)
        result = json.loads(resp.to_json_string())
        
        rows = result.get('Rows', [])
        logger.info(f"Found {len(rows)} instances with TaggerTTL tag in {region}")
        
        return rows
    
    except Exception as e:
        logger.error(f"Error querying TTL instances in {region}: {e}")
        return []


def get_instance_tags(instance_ids: List[str], region: str, cred: credential.Credential) -> Dict[str, Dict[str, str]]:
    """
    Get all tags for given instances from CVM API.
    
    Returns dict mapping instance_id -> {tag_key: tag_value}
    """
    if not instance_ids:
        return {}
    
    try:
        http_profile = HttpProfile()
        http_profile.endpoint = "cvm.tencentcloudapi.com"
        client_profile = ClientProfile()
        client_profile.httpProfile = http_profile
        
        client = cvm_client.CvmClient(cred, region, client_profile)
        
        req = cvm_models.DescribeInstancesRequest()
        params = {
            "InstanceIds": instance_ids
        }
        req.from_json_string(json.dumps(params))
        
        resp = client.DescribeInstances(req)
        result = json.loads(resp.to_json_string())
        
        tags_map = {}
        for instance in result.get('InstanceSet', []):
            instance_id = instance.get('InstanceId')
            tags = {}
            for tag in instance.get('Tags', []):
                tag_key = tag.get('Key')
                tag_value = tag.get('Value')
                if tag_key and tag_value:
                    tags[tag_key] = tag_value
            tags_map[instance_id] = tags
            
        return tags_map
    
    except Exception as e:
        logger.error(f"Error getting instance tags in {region}: {e}")
        return {}





def is_instance_expired(tags: Dict[str, str]) -> tuple[bool, str]:
    """
    Check if instance has exceeded its TTL.
    
    Args:
        tags: Dict of tag_key -> tag_value
    
    Returns:
        Tuple of (is_expired: bool, reason: str)
    """
    # Check if TaggerTTL tag exists - REQUIRED
    ttl_str = tags.get('TaggerTTL')
    if not ttl_str:
        return False, "No TaggerTTL tag found - skipping"
    
    # Parse TTL value (in days)
    try:
        ttl_days = int(ttl_str)
    except ValueError:
        logger.warning(f"Invalid TaggerTTL value '{ttl_str}', skipping instance")
        return False, f"Invalid TaggerTTL value: {ttl_str}"
    
    # Check if TaggerCreated tag exists - REQUIRED
    created_str = tags.get('TaggerCreated')
    if not created_str:
        return False, "No TaggerCreated tag found - skipping"
    
    try:
        # Parse creation date (expecting ISO format or YYYY-MM-DD)
        if 'T' in created_str:
            created_date = datetime.fromisoformat(created_str.replace('Z', '+00:00'))
        else:
            created_date = datetime.strptime(created_str, '%Y-%m-%d')
        
        # Calculate age in days
        now = datetime.now(created_date.tzinfo) if created_date.tzinfo else datetime.now()
        age_days = (now - created_date).days
        
        is_expired = age_days >= ttl_days
        reason = f"Age: {age_days} days, TTL: {ttl_days} days, created: {created_str}, now: {now.strftime('%Y-%m-%d %H:%M:%S')}"
        
        logger.info(f"TTL check: {reason}, expired={is_expired}")
        return is_expired, reason
    
    except Exception as e:
        logger.error(f"Error parsing TaggerCreated date '{created_str}': {e}")
        return False, f"Date parse error: {e}"


def process_ttl_region(region: str, cred: credential.Credential) -> Dict[str, Any]:
    """
    Process TTL cleanup for a specific region.
    
    Terminates instances that have exceeded their TTL based on:
    - TaggerTTL: Number of days (default 7)
    - TaggerCreated: Instance creation date
    """
    logger.info(f"Processing TTL cleanup for region: {region}")
    
    stats = {
        'region': region,
        'total_checked': 0,
        'expired': 0,
        'terminated': 0,
        'failed': 0,
        'skipped': 0,
        'instance_ids': []
    }
    
    try:
        # Get instances with TaggerTTL tag
        ttl_instances = get_ttl_instances(region, cred)
        stats['total_checked'] = len(ttl_instances)
        
        if not ttl_instances:
            logger.info(f"No instances with TaggerTTL found in {region}")
            return stats
        
        # Extract instance IDs
        instance_ids = []
        for instance_resource in ttl_instances:
            resource_id = instance_resource.get('ResourceId')
            if resource_id and resource_id.startswith('ins-'):
                instance_ids.append(resource_id)
        
        if not instance_ids:
            logger.info(f"No valid instance IDs found in {region}")
            return stats
        
        # Get all tags for these instances from CVM API
        instance_tags_map = get_instance_tags(instance_ids, region, cred)
        
        # Check each instance for expiration
        expired_instance_ids = []
        
        for instance_id in instance_ids:
            tags = instance_tags_map.get(instance_id, {})
            logger.info(f"Checking TTL for instance {instance_id}, tags: TaggerTTL={tags.get('TaggerTTL')}, TaggerCreated={tags.get('TaggerCreated')}")
            
            # Check if expired
            is_expired, reason = is_instance_expired(tags)
            
            if is_expired:
                logger.warning(f"Instance {instance_id} is EXPIRED: {reason}")
                expired_instance_ids.append(instance_id)
                stats['expired'] += 1
                stats['instance_ids'].append({
                    'instance_id': instance_id,
                    'status': 'expired',
                    'reason': reason,
                    'tags': tags
                })
            else:
                logger.info(f"Instance {instance_id} not expired: {reason}")
                stats['skipped'] += 1
                stats['instance_ids'].append({
                    'instance_id': instance_id,
                    'status': 'skipped',
                    'reason': reason,
                    'tags': tags
                })
        
        # Terminate expired instances
        if expired_instance_ids:
            logger.warning(f"Terminating {len(expired_instance_ids)} expired instances in {region}")
            success = terminate_instances(expired_instance_ids, region, cred)
            
            if success:
                stats['terminated'] = len(expired_instance_ids)
            else:
                stats['failed'] = len(expired_instance_ids)
        
        logger.info(
            f"TTL cleanup completed for {region}: "
            f"checked={stats['total_checked']}, expired={stats['expired']}, "
            f"terminated={stats['terminated']}, failed={stats['failed']}"
        )
    
    except Exception as e:
        logger.error(f"Error processing TTL in region {region}: {e}", exc_info=True)
        stats['error'] = str(e)
    
    return stats


def process_region(region: str, cred: credential.Credential, in_office_hours: bool) -> Dict[str, Any]:
    """
    Process all tagged instances in a specific region.
    
    If in_office_hours=True: Start stopped instances (requires TaggerAutoOff:YES AND TaggerAutoStart:YES)
    If in_office_hours=False: Stop running instances (requires only TaggerAutoOff:YES)
    
    Returns statistics about the operation.
    """
    logger.info(f"Processing region: {region} (in_office_hours={in_office_hours})")
    
    stats = {
        'region': region,
        'total_tagged': 0,
        'already_stopped': 0,
        'already_running': 0,
        'stopped': 0,
        'started': 0,
        'failed': 0,
        'instance_ids': []
    }
    
    # Get instances based on action
    if in_office_hours:
        # For starting: requires BOTH TaggerAutoOff:YES AND TaggerAutoStart:YES
        tagged_instances = get_instances_for_start(region, cred)
        action = "start"
    else:
        # For stopping: requires only TaggerAutoOff:YES
        tagged_instances = get_instances_for_stop(region, cred)
        action = "stop"
    
    stats['total_tagged'] = len(tagged_instances)
    
    if not tagged_instances:
        logger.info(f"No instances found for {action} in {region}")
        return stats
    
    # Extract instance IDs
    instance_ids = []
    for row in tagged_instances:
        # Try different possible field names
        resource_id = row.get('Resource') or row.get('ResourceId')
        
        if not resource_id:
            logger.warning(f"No Resource/ResourceId field in row: {row}")
            continue
            
        if '/' in resource_id:
            # Resource format: qcs::cvm:region:uin/xxxxx:instance/ins-xxxxx
            instance_id = resource_id.split('/')[-1]
            # Only add if it's a valid instance ID
            if instance_id.startswith('ins-'):
                instance_ids.append(instance_id)
                logger.info(f"Extracted instance ID: {instance_id} from {resource_id}")
            else:
                logger.info(f"Skipping non-instance resource: {resource_id}")
        else:
            # Maybe it's already just the instance ID
            if resource_id.startswith('ins-'):
                instance_ids.append(resource_id)
                logger.info(f"Using direct instance ID: {resource_id}")
            else:
                logger.info(f"Skipping non-instance resource ID: {resource_id}")
    
    stats['instance_ids'] = instance_ids
    
    if not instance_ids:
        logger.warning(f"Could not extract instance IDs from tagged resources in {region}")
        return stats
    
    # Get current status of instances
    status_map = get_instance_status(instance_ids, region, cred)
    
    if in_office_hours:
        # During office hours: START stopped instances (requires both tags)
        instances_to_start = []
        for instance_id in instance_ids:
            status = status_map.get(instance_id, 'UNKNOWN')
            logger.info(f"Instance {instance_id} status: {status}")
            
            if status == 'RUNNING':
                stats['already_running'] += 1
            elif status == 'STOPPED':
                instances_to_start.append(instance_id)
            else:
                logger.warning(f"Instance {instance_id} has unexpected status: {status}")
        
        # Start stopped instances
        if instances_to_start:
            logger.info(f"Starting {len(instances_to_start)} stopped instances in {region}")
            if start_instances(instances_to_start, region, cred):
                stats['started'] = len(instances_to_start)
            else:
                stats['failed'] = len(instances_to_start)
        else:
            logger.info(f"No stopped instances to start in {region}")
    
    else:
        # Outside office hours: STOP running instances (only needs TaggerAutoOff:YES)
        instances_to_stop = []
        for instance_id in instance_ids:
            status = status_map.get(instance_id, 'UNKNOWN')
            logger.info(f"Instance {instance_id} status: {status}")
            
            if status == 'STOPPED':
                stats['already_stopped'] += 1
            elif status == 'RUNNING':
                instances_to_stop.append(instance_id)
            else:
                logger.warning(f"Instance {instance_id} has unexpected status: {status}")
        
        # Stop running instances
        if instances_to_stop:
            logger.info(f"Stopping {len(instances_to_stop)} running instances in {region}")
            if stop_instances(instances_to_stop, region, cred):
                stats['stopped'] = len(instances_to_stop)
            else:
                stats['failed'] = len(instances_to_stop)
        else:
            logger.info(f"No running instances to stop in {region}")
    
    return stats


def main_handler(event, context):
    """
    Main SCF handler function.
    
    This function is called by Tencent Cloud SCF on a schedule (e.g., every 30 minutes).
    
    Action based on office hours:
    - IN office hours: Starts instances with TaggerAutoOff:YES AND TaggerAutoStart:YES
    - OUTSIDE office hours: Stops instances with TaggerAutoOff:YES (AutoStart not required)
    
    Additionally, checks for expired instances with TaggerTTL and TaggerCreated tags
    and terminates them if they exceed their TTL.
    
    Instances without required tags are not affected.
    """
    logger.info("=" * 80)
    logger.info("TC CVM Tag Auto-Management - Start")
    logger.info("=" * 80)
    
    # Log event details
    logger.info(f"Event: {json.dumps(event, indent=2, ensure_ascii=False)}")
    
    try:
        # Check if we're in office hours
        in_office_hours = is_office_hours()
        
        if in_office_hours:
            logger.info("IN office hours - will START stopped instances with both tags")
            action = "start"
        else:
            logger.info("OUTSIDE office hours - will STOP running instances with both tags")
            action = "stop"
        
        # Build credential
        cred = build_credential()
        
        # Get regions to process
        regions = get_regions()
        
        # Process each region for start/stop
        all_stats = []
        total_started = 0
        total_stopped = 0
        total_failed = 0
        
        for region in regions:
            try:
                stats = process_region(region, cred, in_office_hours)
                all_stats.append(stats)
                total_started += stats['started']
                total_stopped += stats['stopped']
                total_failed += stats['failed']
            except Exception as e:
                logger.error(f"Error processing region {region}: {e}")
                all_stats.append({
                    'region': region,
                    'error': str(e)
                })
        
        # Process TTL cleanup for each region
        logger.info("=" * 80)
        logger.info("Starting TTL cleanup process")
        logger.info("=" * 80)
        
        ttl_stats = []
        total_ttl_checked = 0
        total_ttl_expired = 0
        total_ttl_terminated = 0
        total_ttl_failed = 0
        
        for region in regions:
            try:
                ttl_region_stats = process_ttl_region(region, cred)
                ttl_stats.append(ttl_region_stats)
                total_ttl_checked += ttl_region_stats.get('total_checked', 0)
                total_ttl_expired += ttl_region_stats.get('expired', 0)
                total_ttl_terminated += ttl_region_stats.get('terminated', 0)
                total_ttl_failed += ttl_region_stats.get('failed', 0)
            except Exception as e:
                logger.error(f"Error processing TTL in region {region}: {e}")
                ttl_stats.append({
                    'region': region,
                    'error': str(e)
                })
        
        # Add debug info about time calculation
        from datetime import timezone, timedelta
        tz_offset = int(get_env('TIMEZONE_OFFSET', '8'))
        tz = timezone(timedelta(hours=tz_offset))
        now = datetime.now(tz)
        utc_now = datetime.utcnow()
        
        debug_info = {
            'utc_time': utc_now.strftime('%Y-%m-%d %H:%M:%S UTC'),
            'local_time': now.strftime('%Y-%m-%d %H:%M:%S'),
            'timezone_offset': tz_offset,
            'office_hours_start': get_env('OFFICE_HOURS_START', '09:00'),
            'office_hours_end': get_env('OFFICE_HOURS_END', '18:00'),
            'office_days': get_env('OFFICE_DAYS', '0,1,2,3,4'),
            'current_weekday': now.weekday(),
            'current_time': now.strftime('%H:%M')
        }
        
        # Prepare response
        response = {
            'statusCode': 200,
            'body': json.dumps({
                'message': f'Auto-management completed: {action}',
                'action': action,
                'office_hours': in_office_hours,
                'debug': debug_info,
                'start_stop': {
                    'total_started': total_started,
                    'total_stopped': total_stopped,
                    'total_failed': total_failed,
                    'regions': all_stats
                },
                'ttl_cleanup': {
                    'total_checked': total_ttl_checked,
                    'total_expired': total_ttl_expired,
                    'total_terminated': total_ttl_terminated,
                    'total_failed': total_ttl_failed,
                    'regions': ttl_stats
                }
            }, ensure_ascii=False, indent=2)
        }
        
        logger.info("=" * 80)
        logger.info(f"TC CVM Tag Auto-Management - Complete")
        logger.info(f"Start/Stop: started={total_started}, stopped={total_stopped}, failed={total_failed}")
        logger.info(f"TTL Cleanup: checked={total_ttl_checked}, expired={total_ttl_expired}, terminated={total_ttl_terminated}, failed={total_ttl_failed}")
        logger.info("=" * 80)
        
        return response
    
    except Exception as e:
        logger.error(f"Fatal error in main handler: {e}", exc_info=True)
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': str(e)
            })
        }


# For local testing
if __name__ == '__main__':
    # Simulate SCF event
    test_event = {
        'Type': 'Timer',
        'TriggerName': 'test-trigger',
        'Time': datetime.now().isoformat()
    }
    
    test_context = {}
    
    result = main_handler(test_event, test_context)
    print(json.dumps(result, indent=2, ensure_ascii=False))
