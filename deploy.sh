#!/bin/bash

# Build script for TC CVM Tag Auto-Management SCF package
# This script creates a deployment package with all dependencies included

set -e

echo "=========================================="
echo "Building TC CVM Tag Auto-Management Package"
echo "=========================================="

# Clean up previous builds
echo "Cleaning up previous builds..."
rm -rf package/ build/ dist/ *.egg-info
rm -f scf-cvm-shutdown.zip
find . -type f -name "*.pyc" -delete
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

# Create package directory
echo "Creating package directory..."
mkdir -p package

# Install dependencies
echo "Installing dependencies..."
pip3 install -r requirements.txt -t package/

# Create deployment zip
echo "Creating deployment package..."
cd package
zip -r ../scf-cvm-shutdown.zip . -x "*.pyc" -x "*__pycache__*" -x "*.DS_Store"
cd ..

# Add main handler
echo "Adding main handler..."
zip -g scf-cvm-shutdown.zip index.py

echo ""
echo "=========================================="
echo "Build Complete!"
echo "=========================================="
echo ""
echo "Package created: scf-cvm-shutdown.zip"
echo ""
echo "Deployment Instructions:"
echo "------------------------"
echo "1. Upload scf-cvm-shutdown.zip to Tencent Cloud SCF"
echo "2. Set handler to: index.main_handler"
echo "3. Set runtime to: Python 3.9"
echo "4. Configure environment variables:"
echo "   - OFFICE_HOURS_START: '09:00' (optional, default: 09:00)"
echo "   - OFFICE_HOURS_END: '18:00' (optional, default: 18:00)"
echo "   - OFFICE_DAYS: '0,1,2,3,4' (optional, 0=Mon, 6=Sun, default: weekdays)"
echo "   - TIMEZONE_OFFSET: '8' (optional, hours from UTC, default: 8)"
echo "   - REGIONS: (optional, default: all 22 regions, set to limit scope)"
echo "   - DRY_RUN: 'false' (optional, set to 'true' for testing)"
echo ""
echo "5. Attach IAM Role with these permissions:"
echo "   - cvm:DescribeInstances"
echo "   - cvm:StopInstances"
echo "   - cvm:StartInstances"
echo "   - tag:DescribeResourcesByTags"
echo ""
echo "6. Configure Timer Trigger:"
echo "   - Cron expression: 0 */30 * * * * * (every 30 minutes, recommended)"
echo "   - Or: 0 */15 * * * * * (every 15 minutes)"
echo ""
echo "7. IMPORTANT: Tag Requirements"
echo "   Instances must have BOTH tags to be managed:"
echo "   - TaggerAutoOff: YES"
echo "   - TaggerAutoStart: YES"
echo ""
echo "8. Behavior:"
echo "   - IN office hours: Starts stopped instances with both tags"
echo "   - OUTSIDE office hours: Stops running instances with both tags"
echo ""
echo "9. Recommended settings:"
echo "   - Memory: 512 MB"
echo "   - Timeout: 300 seconds"
echo ""
