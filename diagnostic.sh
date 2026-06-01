#!/bin/bash

# Get detailed error response to understand what's actually happening

BASE_URL="${BASE_URL:-https://developer.sandbox.egacoreapi.com}"
SECRET_USERNAME="${SECRET_USERNAME:-GH02331c931bb215de44c9b093c8d2f3ca3563}"
SECRET_PASSWORD="${SECRET_PASSWORD:-048fea7126b2aea0e6d35fb63400a5883397b7bb5adb0222e76e581d42c4bb6a}"

if [ -z "$SECRET_USERNAME" ] || [ -z "$SECRET_PASSWORD" ]; then
  echo "❌ Set credentials!"
  echo "  export SECRET_USERNAME='your_username'"
  echo "  export SECRET_PASSWORD='your_password'"
  exit 1
fi

echo "========================================================================"
echo "DIAGNOSTIC TEST - See Actual Error Messages"
echo "========================================================================"
echo ""

# Step 1: Get token with full response
echo "Step 1: Getting token (full response)..."
echo "========================================================================"
TOKEN_RESPONSE=$(curl -s -X GET \
  "${BASE_URL}/api/auth/token" \
  -u "$SECRET_USERNAME:$SECRET_PASSWORD")

echo "$TOKEN_RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$TOKEN_RESPONSE"

ACCESS_TOKEN=$(echo "$TOKEN_RESPONSE" | grep -o '"developerJwtToken":"[^"]*"' | cut -d'"' -f4)

if [ -z "$ACCESS_TOKEN" ]; then
  echo "❌ No token extracted!"
  exit 1
fi

echo ""
echo "Token extracted: ${ACCESS_TOKEN:0:30}..."
echo ""

# Step 2: Make a single request and show FULL response
echo "Step 2: Making single test request (full response)..."
echo "========================================================================"

curl -v -X POST \
  "${BASE_URL}/api/transactions/collection" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "x-Auth: ${ACCESS_TOKEN}" \
  -d '{
    "paypartnerCode": "MTNGH",
    "amount": 1,
    "accountNoOrCardNoOrMSISDN": "233123456789",
    "accountName": "TestUser",
    "transactionId": "DIAG_'$(date +%s)'",
    "narration": "Diagnostic Test",
    "transCurrencyIso": "GHS",
    "languageId": "en",
    "callback": "https://webhook.site/test"
  }' 2>&1 | tee /tmp/diagnostic_response.log

echo ""
echo ""
echo "========================================================================"
echo "Response saved to: /tmp/diagnostic_response.log"
echo ""
echo "Key things to check in the output above:"
echo "1. HTTP status code (look for '< HTTP')"
echo "2. Response body (error message)"
echo "3. Headers sent (look for 'Authorization:', 'x-Auth:')"
echo ""
echo "========================================================================"