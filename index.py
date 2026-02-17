#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
TC CVM Tag Auto-Management
Automatically manages CVM instances based on tags and office hours:
- TaggerAutoOff:YES - Instance will be stopped outside office hours
- TaggerAutoStart:YES - Instance will be started at beginning of office hours

Both tags must be present for any action to be taken.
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
    
    # Check if today is an office day
    current_day = now.weekday()
    if current_day not in office_days:
        logger.info(f"Not an office day: weekday={current_day}, office_days={office_days}")
        return False
    
    # Check if current time is within office hours
    current_minutes = now.hour * 60 + now.minute
    start_minutes = parse_time(start_time)
    end_minutes = parse_time(end_time)
    
    is_office_time = start_minutes <= current_minutes < end_minutes
    
    logger.info(
        f"Time check: current={now.strftime('%Y-%m-%d %H:%M %Z')}, "
        f"office_hours={start_time}-{end_time}, "
        f"is_office_hours={is_office_time}"
    )
    
    return is_office_time


def build_credential() -> credential.Credential:
    """
    Build Tencent Cloud credential.
    
    Supports two authentication methods:
    1. Environment variables: TENCENTCLOUD_SECRET_ID and TENCENTCLOUD_SECRET_KEY
    2. CAM role (when running in SCF)
    """
    secret_id = get_env('TENCENTCLOUD_SECRET_ID')
    secret_key = get_env('TENCENTCLOUD_SECRET_KEY')
    
    if secret_id and secret_key:
        logger.info("Using credential from environment variables")
        return credential.Credential(secret_id, secret_key)
    else:
        logger.info("Using credential from CAM role")
        return credential.DefaultCredentialProvider().get_credential()


def get_regions() -> List[str]:
    """
    Get list of regions to check for CVM instances.
    
    Can be configured via REGIONS environment variable (comma-separated).
    If not set, returns a default list of common regions.
    """
    regions_str = get_env('REGIONS')
    if regions_str:
        regions = [r.strip() for r in regions_str.split(',') if r.strip()]
        logger.info(f"Using configured regions: {regions}")
        return regions
    
    # Default to common regions
    default_regions = [
        'ap-beijing',
        'ap-shanghai',
        'ap-guangzhou',
        'ap-chengdu',
        'ap-chongqing',
        'ap-nanjing',
        'ap-hongkong',
        'ap-singapore',
    ]
    logger.info(f"Using default regions: {default_regions}")
    return default_regions


def get_tagged_instances(region: str, cred: credential.Credential) -> List[Dict[str, Any]]:
    """
    Get all CVM instances with both TaggerAutoOff:YES AND TaggerAutoStart:YES tags.
    Only instances with both tags will be managed by this function.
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
        logger.error(f"Error querying tagged instances in {region}: {e}")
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


def process_region(region: str, cred: credential.Credential, in_office_hours: bool) -> Dict[str, Any]:
    """
    Process all tagged instances in a specific region.
    
    If in_office_hours=True: Start stopped instances
    If in_office_hours=False: Stop running instances
    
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
    
    # Get instances with both required tags
    tagged_instances = get_tagged_instances(region, cred)
    stats['total_tagged'] = len(tagged_instances)
    
    if not tagged_instances:
        logger.info(f"No tagged instances found in {region}")
        return stats
    
    # Extract instance IDs
    instance_ids = []
    for row in tagged_instances:
        resource_id = row.get('Resource')
        if resource_id and '/' in resource_id:
            # Resource format: qcs::cvm:region:uin/xxxxx:instance/ins-xxxxx
            instance_id = resource_id.split('/')[-1]
            instance_ids.append(instance_id)
    
    stats['instance_ids'] = instance_ids
    
    if not instance_ids:
        logger.warning(f"Could not extract instance IDs from tagged resources in {region}")
        return stats
    
    # Get current status of instances
    status_map = get_instance_status(instance_ids, region, cred)
    
    if in_office_hours:
        # During office hours: START stopped instances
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
        # Outside office hours: STOP running instances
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
    
    This function is called by Tencent Cloud SCF on a schedule (e.g., every 15-30 minutes).
    
    Action based on office hours:
    - IN office hours: Starts instances with TaggerAutoOff:YES AND TaggerAutoStart:YES
    - OUTSIDE office hours: Stops instances with TaggerAutoOff:YES AND TaggerAutoStart:YES
    
    Instances without BOTH tags are not affected.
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
        
        # Process each region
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
        
        # Prepare response
        response = {
            'statusCode': 200,
            'body': json.dumps({
                'message': f'Auto-management completed: {action}',
                'action': action,
                'office_hours': in_office_hours,
                'total_started': total_started,
                'total_stopped': total_stopped,
                'total_failed': total_failed,
                'regions': all_stats
            }, ensure_ascii=False, indent=2)
        }
        
        logger.info("=" * 80)
        logger.info(f"TC CVM Tag Auto-Management - Complete: started={total_started}, stopped={total_stopped}, failed={total_failed}")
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
