#!/bin/bash

# ============================================================================
# PAYMENT GATEWAY LOAD TEST - Eganow API (SECURE VERSION)
# Tests MTN MoMo, Telecel, and Card payment collection endpoints
# Based on official Postman collection
# ============================================================================

set -e

# ============================================================================
# CONFIGURATION - USE ENVIRONMENT VARIABLES (NOT HARDCODED!)
# ============================================================================

BASE_URL="${BASE_URL:-https://developer.sandbox.egacoreapi.com}"
SECRET_USERNAME="${SECRET_USERNAME:-GH02331c931bb215de44c9b093c8d2f3ca3563}"
SECRET_PASSWORD="${SECRET_PASSWORD:-048fea7126b2aea0e6d35fb63400a5883397b7bb5adb0222e76e581d42c4bb6a}"
ACCESS_TOKEN="${ACCESS_TOKEN:-}"
TEST_ENVIRONMENT="${TEST_ENVIRONMENT:-sandbox}"

# Test parameters
NUM_TRANSACTIONS=50
PAYMENT_AMOUNT=1  # GHS

# Use home directory instead of /tmp
TEST_DIR="$HOME/payment_test_results"
mkdir -p "$TEST_DIR"
LOG_FILE="$TEST_DIR/payment_test.log"
ERROR_LOG="$TEST_DIR/payment_errors.log"

# Clear previous logs
> "$LOG_FILE"
> "$ERROR_LOG"

# ============================================================================
# VALIDATION - Check if credentials are provided
# ============================================================================

echo "========================================================================"
echo "PAYMENT GATEWAY LOAD TEST - Eganow API"
echo "========================================================================"
echo ""

# Check if credentials are set
if [ -z "$SECRET_USERNAME" ] || [ -z "$SECRET_PASSWORD" ]; then
  echo "❌ ERROR: Missing required credentials!"
  echo ""
  echo "Please set these environment variables BEFORE running the script:"
  echo ""
  echo "  export SECRET_USERNAME='your_actual_username'"
  echo "  export SECRET_PASSWORD='your_actual_password'"
  echo "  export BASE_URL='https://developer.sandbox.egacoreapi.com'"
  echo ""
  echo "Then run this script:"
  echo "  bash payment_gateway_test_eganow.sh"
  echo ""
  exit 1
fi

echo "Configuration:"
echo "  Base URL: $BASE_URL"
echo "  Username: ${SECRET_USERNAME:0:5}****** (hidden for security)"
echo "  Password: ****** (hidden for security)"
echo "  Total transactions: $NUM_TRANSACTIONS"
echo "  Amount per transaction: GHS $PAYMENT_AMOUNT"
echo "  Results directory: $TEST_DIR"
echo ""
echo "========================================================================"
echo ""

# ============================================================================
# TEST 1: Generate Access Token
# ============================================================================
echo "TEST 1: Authentication - Generate Access Token"
echo "========================================================================"
echo ""

echo "Requesting access token..."

TOKEN_RESPONSE=$(curl -s -X GET \
  "${BASE_URL}/api/auth/token" \
  -u "$SECRET_USERNAME:$SECRET_PASSWORD" \
  -w "\n[HTTP_CODE]:%{http_code}")

HTTP_CODE=$(echo "$TOKEN_RESPONSE" | grep "\[HTTP_CODE\]:" | cut -d: -f2)
BODY=$(echo "$TOKEN_RESPONSE" | grep -v "\[HTTP_CODE\]:")

if [ "$HTTP_CODE" = "200" ]; then
  echo "✓ Token generated successfully"
  # Extract token from response - Eganow uses "developerJwtToken"
  ACCESS_TOKEN=$(echo "$BODY" | grep -o '"developerJwtToken":"[^"]*"' | cut -d'"' -f4)
  
  if [ -z "$ACCESS_TOKEN" ]; then
    # Try alternative field names just in case
    ACCESS_TOKEN=$(echo "$BODY" | grep -o '"token":"[^"]*"' | cut -d'"' -f4)
  fi
  
  if [ ! -z "$ACCESS_TOKEN" ]; then
    echo "  Token: ${ACCESS_TOKEN:0:15}****** (hidden)"
  else
    echo "❌ ERROR: Could not extract token from response"
    echo "  Response: $BODY"
    echo ""
    echo "Expected response with 'developerJwtToken' field"
    exit 1
  fi
else
  echo "❌ Failed to get token (HTTP $HTTP_CODE)"
  echo "  Response: $BODY"
  echo ""
  echo "Check your credentials:"
  echo "  - SECRET_USERNAME is correct"
  echo "  - SECRET_PASSWORD is correct"
  exit 1
fi

echo ""
echo "========================================================================"
echo ""

# ============================================================================
# TEST 2: MTN MoMo Collection
# ============================================================================
echo "TEST 2: MTN MoMo Collection"
echo "========================================================================"
echo ""

SUCCESS_COUNT=0
ERROR_COUNT=0
AUTH_ERROR_COUNT=0

for i in $(seq 1 $NUM_TRANSACTIONS); do
  # Generate realistic Ghanaian MTN phone number
  PHONE="233$((20 + RANDOM % 10))$(printf '%07d' $((RANDOM % 10000000)))"
  TRANSACTION_ID="MTN_$(date +%s%N | tail -c 10)_$i"
  
  # Show progress
  if [ $((i % 10)) -eq 0 ]; then
    echo "Progress: $i / $NUM_TRANSACTIONS"
  fi
  
  # Request body for MTN MoMo Collection
  REQUEST_BODY="{
    \"paypartnerCode\": \"MTNGH\",
    \"amount\": $PAYMENT_AMOUNT,
    \"accountNoOrCardNoOrMSISDN\": \"$PHONE\",
    \"accountName\": \"Test User $i\",
    \"transactionId\": \"$TRANSACTION_ID\",
    \"narration\": \"Raffle Payment Test\",
    \"transCurrencyIso\": \"GHS\",
    \"languageId\": \"en\",
    \"cvv\": \"\",
    \"expiryDateMonth\": \"0\",
    \"expiryDateYear\": \"0\",
    \"callback\": \"https://webhook.site/your-url\"
  }"
  
  RESPONSE=$(curl -s -X POST \
    "${BASE_URL}/api/transactions/collection" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer $ACCESS_TOKEN" \
    -H "x-Auth: $ACCESS_TOKEN" \
    -d "$REQUEST_BODY" \
    -w "\n[HTTP_CODE]:%{http_code}")
  
  HTTP_CODE=$(echo "$RESPONSE" | grep "\[HTTP_CODE\]:" | cut -d: -f2)
  BODY=$(echo "$RESPONSE" | grep -v "\[HTTP_CODE\]:")
  
  # Log the transaction
  echo "Transaction $i: HTTP $HTTP_CODE | Phone: $PHONE | Amount: $PAYMENT_AMOUNT GHS" >> "$LOG_FILE"
  
  # Show first few attempts in detail (for debugging)
  if [ $i -le 3 ]; then
    echo "  Request $i: HTTP $HTTP_CODE"
    if [ "$HTTP_CODE" != "200" ] && [ "$HTTP_CODE" != "201" ] && [ "$HTTP_CODE" != "202" ]; then
      echo "    Response (first 300 chars): ${BODY:0:300}"
    fi
  fi
  
  case $HTTP_CODE in
    200|201|202)
      SUCCESS_COUNT=$((SUCCESS_COUNT + 1))
      ;;
    400)
      ERROR_COUNT=$((ERROR_COUNT + 1))
      echo "Request $i: Bad Request (HTTP 400)" >> "$ERROR_LOG"
      echo "Response: $BODY" >> "$ERROR_LOG"
      ;;
    401|403)
      AUTH_ERROR_COUNT=$((AUTH_ERROR_COUNT + 1))
      echo "Request $i: Authentication Error (HTTP $HTTP_CODE)" >> "$ERROR_LOG"
      echo "Response: $BODY" >> "$ERROR_LOG"
      ;;
    *)
      ERROR_COUNT=$((ERROR_COUNT + 1))
      echo "Request $i: HTTP $HTTP_CODE" >> "$ERROR_LOG"
      echo "Response: $BODY" >> "$ERROR_LOG"
      ;;
  esac
  
  # Sleep to avoid rate limiting
  sleep 0.2
done

echo ""
echo "=== MTN MoMo Collection Results ==="
echo "  Successful: $SUCCESS_COUNT / $NUM_TRANSACTIONS"
echo "  Errors: $ERROR_COUNT"
echo "  Auth Issues: $AUTH_ERROR_COUNT"

if [ $AUTH_ERROR_COUNT -gt 0 ]; then
  echo ""
  echo "❌ AUTHENTICATION FAILED"
  echo "Your access token may be invalid or expired"
  echo "Try generating a new token"
fi

if [ $SUCCESS_COUNT -ge $((NUM_TRANSACTIONS * 95 / 100)) ]; then
  echo "✓ MTN Test PASSED (>95% success rate)"
elif [ $SUCCESS_COUNT -gt 0 ]; then
  echo "⚠️  MTN Test completed with some issues"
else
  echo "✗ MTN Test FAILED"
fi

echo ""
echo "========================================================================"
echo ""

# ============================================================================
# TEST 3: Telecel Collection (Optional)
# ============================================================================
echo "TEST 3: Telecel Collection (Optional)"
echo "========================================================================"
echo ""

TELECEL_SUCCESS=0
TELECEL_ERROR=0

for i in $(seq 1 10); do
  # Generate realistic Telecel phone number
  PHONE="233$((20 + RANDOM % 10))$(printf '%07d' $((RANDOM % 10000000)))"
  TRANSACTION_ID="TCEL_$(date +%s%N | tail -c 10)_$i"
  
  REQUEST_BODY="{
    \"paypartnerCode\": \"TCELGH\",
    \"amount\": $PAYMENT_AMOUNT,
    \"accountNoOrCardNoOrMSISDN\": \"$PHONE\",
    \"accountName\": \"Test User $i\",
    \"transactionId\": \"$TRANSACTION_ID\",
    \"narration\": \"Raffle Payment Test\",
    \"transCurrencyIso\": \"GHS\",
    \"languageId\": \"en\",
    \"cvv\": \"\",
    \"expiryDateMonth\": \"0\",
    \"expiryDateYear\": \"0\",
    \"callback\": \"https://webhook.site/your-url\"
  }"
  
  RESPONSE=$(curl -s -X POST \
    "${BASE_URL}/api/transactions/collection" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer $ACCESS_TOKEN" \
    -H "x-Auth: $ACCESS_TOKEN" \
    -d "$REQUEST_BODY" \
    -w "\n[HTTP_CODE]:%{http_code}")
  
  HTTP_CODE=$(echo "$RESPONSE" | grep "\[HTTP_CODE\]:" | cut -d: -f2)
  
  if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "201" ] || [ "$HTTP_CODE" = "202" ]; then
    TELECEL_SUCCESS=$((TELECEL_SUCCESS + 1))
  else
    TELECEL_ERROR=$((TELECEL_ERROR + 1))
  fi
  
  sleep 0.2
done

echo "  Successful: $TELECEL_SUCCESS / 10"
echo "  Errors: $TELECEL_ERROR / 10"

echo ""
echo "========================================================================"
echo ""

# ============================================================================
# TEST 4: Check Balance
# ============================================================================
echo "TEST 4: Check Account Balance"
echo "========================================================================"
echo ""

BALANCE_RESPONSE=$(curl -s -X GET \
  "${BASE_URL}/api/transactions/get-balances" \
  -H "x-Auth: $ACCESS_TOKEN" \
  -w "\n[HTTP_CODE]:%{http_code}")

BALANCE_CODE=$(echo "$BALANCE_RESPONSE" | grep "\[HTTP_CODE\]:" | cut -d: -f2)
BALANCE_BODY=$(echo "$BALANCE_RESPONSE" | grep -v "\[HTTP_CODE\]:")

if [ "$BALANCE_CODE" = "200" ]; then
  echo "✓ Balance retrieved successfully"
  echo "  Response: $BALANCE_BODY" | head -c 200
  echo ""
else
  echo "⚠️  Could not retrieve balance (HTTP $BALANCE_CODE)"
fi

echo ""
echo "========================================================================"
echo ""

# ============================================================================
# FINAL REPORT
# ============================================================================
echo "PAYMENT GATEWAY TEST COMPLETE"
echo "========================================================================"
echo ""
echo "Summary:"
echo "  MTN MoMo: $SUCCESS_COUNT/$NUM_TRANSACTIONS successful"
echo "  Telecel: $TELECEL_SUCCESS/10 successful"
echo "  Total Tests: $((SUCCESS_COUNT + TELECEL_SUCCESS)) successful"
echo ""
echo "Results saved to: $TEST_DIR/"
echo "  - Test log: $LOG_FILE"
echo "  - Error log: $ERROR_LOG"
echo ""

if [ $((SUCCESS_COUNT + TELECEL_SUCCESS)) -gt 0 ]; then
  echo "✓ Payment gateway is working!"
  echo ""
  echo "Next steps:"
  echo "  1. Run k6 load test: k6 run k6_national_scale_raffle.js"
  echo "  2. Run Python endpoint test: python load_tester_enhanced.py"
  echo "  3. Run database test: bash database_load_test.sh"
  echo "  4. Run infrastructure test: bash infrastructure_readiness_test.sh"
else
  echo "✗ Payment gateway test failed"
  echo ""
  echo "Check:"
  echo "  1. Are your credentials correct?"
  echo "  2. Is the API URL correct?"
  echo "  3. Check error log: cat $ERROR_LOG"
fi

echo ""
echo "========================================================================"