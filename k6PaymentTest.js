import http from 'k6/http';
import { sleep, check, group } from 'k6';
import { Rate, Trend, Counter } from 'k6/metrics';
import encoding from 'k6/encoding';

// ===== CUSTOM METRICS =====
const errorRate = new Rate('payment_error_rate');
const responseTime = new Trend('payment_response_time');
const authTime = new Trend('auth_response_time');
const authFailures = new Counter('auth_failures');
const authSuccess = new Counter('auth_success');
const paymentFailures = new Counter('payment_failures');
const paymentSuccess = new Counter('successful_payments');
const totalTransactions = new Counter('total_transactions');
const mtnPayments = new Counter('mtn_payments');
const tcelPayments = new Counter('tcel_payments');
const tokenReuses = new Counter('token_reuses');
const xAuthHeaderMissing = new Counter('xauth_missing');

// Manual counters
let manualActiveUsers = 0;
let manualTotalAuth = 0;

// ===== CONFIGURATION =====
const BASE_URL = 'https://developer.sandbox.egacoreapi.com';
const SECRET_USERNAME = __ENV.EGANOW_USERNAME || 'GH02331c931bb215de44c9b093c8d2f3ca3563';
const SECRET_PASSWORD = __ENV.EGANOW_PASSWORD || '048fea7126b2aea0e6d35fb63400a5883397b7bb5adb0222e76e581d42c4bb6a';
const X_AUTH_TOKEN = __ENV.EGANOW_X_AUTH || 'GH0233R0gwMjMzMWM5MzFiYjIxNWRlNDRjOWIwOTNjOGQyZjNjYTM1NjM6MDQ4ZmVhNzEyNmIyYWVhMGU2ZDM1ZmI2MzQwMGE1ODgzMzk3YjdiYjVhZGIwMjIyZTc2ZTU4MWQ0MmM0YmI2YQ==';  // NEW: x-Auth token from dashboard

// Token caching
let cachedToken = null;
let cachedXAuth = null;
let tokenTimestamp = null;
const TOKEN_LIFETIME = 50 * 60 * 1000;

// Payment providers
const PAYMENT_PARTNERS = [
  { code: 'MTNGH', name: 'MTN', weight: 0.75, counter: mtnPayments },
  { code: 'TCELGH', name: 'Telecel', weight: 0.25, counter: tcelPayments },
];

// Ghana phone prefixes
const GHANA_PREFIXES = {
  MTN: ['20', '50', '54', '55', '59'],
  TCEL: ['24', '26'],
};

// ===== BURST LOAD TEST STAGES =====
export const options = {
  stages: [
    // BURST: Jump straight to 5000 users (NO RAMP!)
    { duration: '30s', target: 5000 },
    
    // Sustain burst for 2 minutes
    { duration: '2m', target: 5000 },
    
    // Cool down
    { duration: '30s', target: 0 },
  ],

  thresholds: {
    'payment_response_time': [
      'p(50)<2000',
      'p(95)<5000',
      'p(99)<10000',
      'avg<3000',
    ],
    'auth_response_time': [
      'p(95)<3000',
      'avg<1500',
    ],
    'payment_error_rate': ['rate<0.05'],
    'http_req_failed': ['rate<0.05'],
    'payment_failures': ['rate<0.10'],
  },
};

// ===== MAIN TEST FUNCTION =====
export default function () {
  manualActiveUsers++;

  // Each user makes 30 rapid requests
  for (let i = 0; i < 30; i++) {
    // 20% check eligibility first
    if (Math.random() < 0.2) {
      checkEligibility();
    }
    
    // Make payment
    processPayment();

    // Minimal delay between requests
    sleep(Math.random() * 0.2);
  }

  manualActiveUsers--;
}

// ===== CHECK ELIGIBILITY =====
function checkEligibility() {
  group('Eligibility', () => {
    const res = http.get(`${BASE_URL}/api/eligibility`, {
      timeout: '30s',
      tags: { name: 'eligibility' },
    });

    check(res, {
      'eligibility ok': (r) => r.status === 200,
    });
  });
}

// ===== PAYMENT PROCESSING =====
function processPayment() {
  let token = null;
  let xAuth = null;

  // Get or reuse token
  group('Auth', () => {
    const now = Date.now();
    
    // Try to reuse token
    if (cachedToken && tokenTimestamp && (now - tokenTimestamp) < TOKEN_LIFETIME) {
      token = cachedToken;
      xAuth = cachedXAuth;
      tokenReuses.add(1);
      return;
    }

    // Get new token
    manualTotalAuth++;
    
    // Build Basic Auth header manually using K6's encoding module
    const credentials = `${SECRET_USERNAME}:${SECRET_PASSWORD}`;
    const encodedCredentials = encoding.b64encode(credentials);  // Base64 encode
    
    // Build headers
    const authHeaders = {
      'Authorization': `Basic ${encodedCredentials}`,
      'Content-Type': 'application/json',
    };
    
    // Add x-Auth if provided
    if (X_AUTH_TOKEN) {
      authHeaders['x-Auth'] = X_AUTH_TOKEN;
    }
    
    // Make auth request with explicit Basic Auth header
    const authRes = http.get(`${BASE_URL}/api/auth/token`, {
      headers: authHeaders,
      timeout: '30s',
      tags: { name: 'auth' },
    });

    authTime.add(authRes.timings.duration);

    const authSuccessCheck = check(authRes, {
      'auth 200': (r) => r.status === 200,
      'has token': (r) => r.body.includes('developerJwtToken'),
    });

    if (authSuccessCheck) {
      authSuccess.add(1);
      try {
        const body = JSON.parse(authRes.body);
        token = body.developerJwtToken;
        
        // Also check if x-Auth token is in response (for future use)
        if (body.xAuth || body['x-Auth']) {
          xAuth = body.xAuth || body['x-Auth'];
        } else if (X_AUTH_TOKEN) {
          // Use the one from environment if provided
          xAuth = X_AUTH_TOKEN;
        }
        
        cachedToken = token;
        cachedXAuth = xAuth;
        tokenTimestamp = Date.now();
      } catch (e) {
        authFailures.add(1);
        errorRate.add(1);
        return;
      }
    } else {
      authFailures.add(1);
      errorRate.add(1);
      
      // Log what we got back
      if (authRes.status !== 200) {
        console.error(`Auth failed with HTTP ${authRes.status}: ${authRes.body.substring(0, 200)}`);
      }
      return;
    }
  });

  // Exit if no token
  if (!token) {
    return;
  }

  // Select payment provider
  const provider = selectPaymentProvider();

  // Generate transaction
  const txnData = generateTransaction(provider);

  // Make payment request
  group('Payment', () => {
    const payload = {
      paypartnerCode: provider.code,
      amount: txnData.amount,
      accountNoOrCardNoOrMSISDN: txnData.phone,
      accountName: txnData.accountName,
      transactionId: txnData.transactionId,
      narration: 'Ghana Raffle Burst Test - 150K',
      transCurrencyIso: 'GHS',
      languageId: 'en',
      cvv: '000',
      expiryDateMonth: '0',
      expiryDateYear: '0',
      callback: 'https://webhook.site/burst-test',
    };

    // Build headers - INCLUDE x-Auth if available
    const headers = {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    };
    
    // Add x-Auth header if we have it
    if (xAuth) {
      headers['x-Auth'] = xAuth;
    } else if (X_AUTH_TOKEN) {
      headers['x-Auth'] = X_AUTH_TOKEN;
    }

    const txnRes = http.post(
      `${BASE_URL}/api/transactions/collection`,
      JSON.stringify(payload),
      {
        headers: headers,
        timeout: '30s',
        tags: {
          name: 'payment',
          provider: provider.name,
        },
      }
    );

    totalTransactions.add(1);
    provider.counter.add(1);
    responseTime.add(txnRes.timings.duration);

    const txnSuccess = check(txnRes, {
      'payment success': (r) => [200, 201, 202].includes(r.status),
      'no 4xx': (r) => r.status < 400,
      'response < 10s': (r) => r.timings.duration < 10000,
    });

    if (txnSuccess) {
      paymentSuccess.add(1);
      errorRate.add(0);
    } else {
      paymentFailures.add(1);
      errorRate.add(1);

      if (txnRes.status >= 400) {
        console.error(
          `Payment failed [${provider.name}] HTTP ${txnRes.status}: ${txnRes.body.substring(0, 150)}`
        );
      }
    }
  });
}

// ===== UTILITIES =====

function selectPaymentProvider() {
  return Math.random() < 0.75 ? PAYMENT_PARTNERS[0] : PAYMENT_PARTNERS[1];
}

function generateTransaction(provider) {
  const prefixes = GHANA_PREFIXES[provider.name];
  const prefix = prefixes[Math.floor(Math.random() * prefixes.length)];
  const suffix = String(Math.floor(Math.random() * 10000000)).padStart(7, '0');
  const phone = '233' + prefix + suffix;

  const amounts = [1, 2, 5, 10, 15, 20, 25, 50, 100];
  const amount = amounts[Math.floor(Math.random() * amounts.length)];

  const transactionId = `BURST_${Date.now()}_${Math.random().toString(36).substring(2, 8)}`;

  const names = ['Kwame', 'Ama', 'Yaw', 'Akosua', 'Kofi', 'Abena', 'Nana', 'Aba'];
  const surnames = ['Mensah', 'Boateng', 'Asante', 'Owusu', 'Quarcoo', 'Amponsah'];
  const accountName = `${names[Math.floor(Math.random() * names.length)]} ${surnames[Math.floor(Math.random() * surnames.length)]}`;

  return { phone, amount, transactionId, accountName };
}

// ===== TEST SUMMARY =====
export function teardown(data) {
  console.log('\n' + '='.repeat(90));
  console.log('🔥 EGANOW PAYMENT GATEWAY - BURST LOAD TEST (150,000 REQUESTS)');
  console.log('='.repeat(90));

  console.log('\n⚡ BURST LOAD SCENARIO');
  console.log('  Concurrent Users Target: 5,000');
  console.log('  Requests per User: 30');
  console.log('  Total Requests Target: 150,000');
  console.log('  X-Auth Header: ' + (X_AUTH_TOKEN ? 'INCLUDED' : 'Not provided'));

  const totalTxns = totalTransactions.value;
  const successTxns = paymentSuccess.value;
  const failedTxns = paymentFailures.value;
  const authFails = authFailures.value;
  const authSucc = authSuccess.value;
  const tokenReuse = tokenReuses.value;

  console.log('\n📊 ACTUAL RESULTS');
  console.log('  Total Requests Made: ' + totalTxns);
  console.log('  Successful: ' + successTxns);
  console.log('  Failed: ' + failedTxns);
  console.log('  Auth Failures: ' + authFails);
  console.log('  Auth Successes: ' + authSucc);
  console.log('  Completion Rate: ' + ((totalTxns / 150000) * 100).toFixed(1) + '%');

  const successRate = totalTxns > 0
    ? ((successTxns / totalTxns) * 100).toFixed(2)
    : '0';

  console.log('\n✅ SUCCESS METRICS');
  console.log('  Success Rate: ' + successRate + '%');
  console.log('  Failure Rate: ' + (100 - parseFloat(successRate)).toFixed(2) + '%');

  console.log('\n💳 PAYMENT BREAKDOWN');
  console.log('  MTN MoMo: ' + mtnPayments.value);
  console.log('  Telecel: ' + tcelPayments.value);

  console.log('\n⚡ BURST EFFICIENCY');
  console.log('  Unique Auth Calls: ' + manualTotalAuth);
  console.log('  Token Reuses: ' + tokenReuse);
  const authReduction = manualTotalAuth > 0 
    ? (((totalTxns - manualTotalAuth) / totalTxns) * 100).toFixed(1)
    : '99+';
  console.log('  Auth Reduction: ' + authReduction + '%');

  const rateNum = parseFloat(successRate);
  let status = '';
  let verdict = '';

  if (rateNum >= 90) {
    status = '✅ EXCELLENT BURST CAPACITY';
    verdict = 'Eganow can absorb sudden 5,000 concurrent user spike. READY FOR LAUNCH';
  } else if (rateNum >= 80) {
    status = '⚠️  ACCEPTABLE BURST HANDLING';
    verdict = 'Eganow handles spike with degradation. Ready but monitor, may need contingency';
  } else if (rateNum >= 70) {
    status = '❌ STRUGGLING UNDER BURST';
    verdict = 'Not ready for peak launch, needs optimization';
  } else {
    status = '❌ BURST TEST FAILED';
    verdict = 'DO NOT LAUNCH - needs major capacity upgrade';
  }

  console.log('\n' + '='.repeat(90));
  console.log('🎯 VERDICT: ' + status);
  console.log('   ' + verdict);
  console.log('   Success Rate: ' + successRate + '%');
  console.log('='.repeat(90) + '\n');
}