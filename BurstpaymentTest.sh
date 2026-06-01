#!/bin/bash

# ============================================================================
# CONCURRENT PAYMENT LOAD TEST - Eganow API
# Using a completely different approach that mirrors the sequential test
# ============================================================================

BASE_URL="${BASE_URL:-https://developer.sandbox.egacoreapi.com}"
SECRET_USERNAME="${SECRET_USERNAME:-GH02331c931bb215de44c9b093c8d2f3ca3563}"
SECRET_PASSWORD="${SECRET_PASSWORD:-048fea7126b2aea0e6d35fb63400a5883397b7bb5adb0222e76e581d42c4bb6a}"

CONCURRENT_USERS=1000
TRANSACTIONS_PER_USER=10
TOTAL_TRANSACTIONS=$((CONCURRENT_USERS * TRANSACTIONS_PER_USER))

TEST_DIR="$HOME/payment_load_test_results"
mkdir -p "$TEST_DIR"
LOG_FILE="$TEST_DIR/payment_concurrent.log"
RESULTS_FILE="$TEST_DIR/payment_concurrent_results.json"

> "$LOG_FILE"

echo "========================================================================"
echo "CONCURRENT PAYMENT GATEWAY LOAD TEST - Eganow API"
echo "========================================================================"
echo ""
echo "Config: $CONCURRENT_USERS users × $TRANSACTIONS_PER_USER txns = $TOTAL_TRANSACTIONS total"
echo ""

# Validate
if [ -z "$SECRET_USERNAME" ] || [ -z "$SECRET_PASSWORD" ]; then
  echo "❌ ERROR: Set credentials!"
  echo "  export SECRET_USERNAME='your_username'"
  echo "  export SECRET_PASSWORD='your_password'"
  exit 1
fi

# ============================================================================
# GET TOKEN
# ============================================================================
echo "Getting token..."

TOKEN_RESPONSE=$(curl -s -X GET \
  "${BASE_URL}/api/auth/token" \
  -u "$SECRET_USERNAME:$SECRET_PASSWORD")

ACCESS_TOKEN=$(echo "$TOKEN_RESPONSE" | grep -o '"developerJwtToken":"[^"]*"' | cut -d'"' -f4)

if [ -z "$ACCESS_TOKEN" ]; then
  echo "❌ Failed to get token"
  exit 1
fi

echo "✓ Token: ${ACCESS_TOKEN:0:15}..."
echo ""
echo "Running $TOTAL_TRANSACTIONS transactions in parallel..."
echo ""

TEST_START=$(date +%s%N)

# ============================================================================
# KEY INSIGHT: The issue is variable substitution in parallel subshells
# Solution: Use a HERE document with explicit variable passing
# ============================================================================

# Counter for results
SUCCESS=0
FAILED=0

# Run transactions in parallel using background jobs
for user_id in $(seq 1 $CONCURRENT_USERS); do
  (
    for txn_num in $(seq 1 $TRANSACTIONS_PER_USER); do
      # Generate unique values for this transaction
      PHONE="233$((20 + RANDOM % 10))$(printf '%07d' $((RANDOM % 10000000)))"
      TXN_ID="LOAD_${user_id}_${txn_num}_$(date +%s%N | tail -c 10)"
      
      # Make request - using proper JSON escaping WITH CVV
      HTTP_CODE=$(curl -s -X POST \
        "${BASE_URL}/api/transactions/collection" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer ${ACCESS_TOKEN}" \
        -H "x-Auth: ${ACCESS_TOKEN}" \
        --data-binary @- \
        -w "%{http_code}" \
        -o /dev/null << PAYLOAD
{
  "paypartnerCode": "MTNGH",
  "amount": 1,
  "accountNoOrCardNoOrMSISDN": "${PHONE}",
  "accountName": "User${user_id}",
  "transactionId": "${TXN_ID}",
  "narration": "Load Test",
  "transCurrencyIso": "GHS",
  "languageId": "en",
  "cvv": "000",
  "expiryDateMonth": "0",
  "expiryDateYear": "0",
  "callback": "https://webhook.site/test"
}
PAYLOAD
)
      
      # Log result
      echo "${user_id},${txn_num},${HTTP_CODE}" >> "$LOG_FILE"
      
      # Show progress
      if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "201" ] || [ "$HTTP_CODE" = "202" ]; then
        echo -n "."
      else
        echo -n "E"
      fi
    done
  ) &
done

# Wait for all background jobs to complete
wait

TEST_END=$(date +%s%N)
TOTAL_TIME=$(echo "scale=2; ($TEST_END - $TEST_START) / 1000000000" | bc)

echo ""
echo ""
echo "========================================================================"
echo "Results Analysis"
echo "========================================================================"
echo ""

SUCCESSFUL=$(grep ",20[0-2]$" "$LOG_FILE" 2>/dev/null | wc -l || echo "0")
FAILED=$(grep -v ",20[0-2]$" "$LOG_FILE" 2>/dev/null | wc -l || echo "0")
SUCCESS_RATE=$(echo "scale=1; ($SUCCESSFUL / $TOTAL_TRANSACTIONS) * 100" | bc 2>/dev/null || echo "0")
THROUGHPUT=$(echo "scale=2; $TOTAL_TRANSACTIONS / $TOTAL_TIME" | bc 2>/dev/null || echo "0")

echo "Summary:"
echo "  Total: $TOTAL_TRANSACTIONS"
echo "  Successful: $SUCCESSFUL"
echo "  Failed: $FAILED"
echo "  Success Rate: ${SUCCESS_RATE}%"
echo "  Time: ${TOTAL_TIME}s"
echo "  Throughput: ${THROUGHPUT} TPS"
echo ""

# HTTP code breakdown
echo "HTTP Codes:"
if [ -f "$LOG_FILE" ]; then
  awk -F',' '{print $3}' "$LOG_FILE" 2>/dev/null | sort | uniq -c | while read count code; do
    pct=$(echo "scale=1; ($count / $TOTAL_TRANSACTIONS) * 100" | bc 2>/dev/null)
    echo "  HTTP $code: $count ($pct%)"
  done
fi
echo ""

# Generate JSON
cat > "$RESULTS_FILE" << JSONEOF
{
  "test_type": "Concurrent Payment Load Test",
  "api": "Eganow",
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "configuration": {
    "concurrent_users": $CONCURRENT_USERS,
    "transactions_per_user": $TRANSACTIONS_PER_USER,
    "total_transactions": $TOTAL_TRANSACTIONS
  },
  "results": {
    "successful": $SUCCESSFUL,
    "failed": $FAILED,
    "success_rate_percent": $SUCCESS_RATE,
    "total_time_seconds": $TOTAL_TIME,
    "throughput_tps": $THROUGHPUT
  },
  "status": "$([ $(echo "$SUCCESS_RATE >= 95" | bc 2>/dev/null || echo "0") -eq 1 ] && echo "PASSED" || echo "FAILED")"
}
JSONEOF

echo "========================================================================"
if [ $(echo "$SUCCESS_RATE >= 95" | bc 2>/dev/null || echo "0") -eq 1 ]; then
  echo "✓ PAYMENT LOAD TEST PASSED"
  echo ""
  echo "Payment gateway successfully handled:"
  echo "  - $CONCURRENT_USERS concurrent users"
  echo "  - ${THROUGHPUT} transactions per second"
  echo "  - ${SUCCESS_RATE}% success rate"
else
  echo "⚠️  Test completed"
  echo "  Success Rate: ${SUCCESS_RATE}%"
  echo "  If <95%: Check /tmp/debug.log"
fi
echo ""
echo "========================================================================"