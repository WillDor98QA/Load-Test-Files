import http from 'k6/http';
import { sleep, check } from 'k6';
import { Rate, Trend } from 'k6/metrics';

// Custom metrics
const errorRate = new Rate('error_rate');
const responseTime = new Trend('response_time');

export const options = {
  stages: [
    { duration: '2m', target: 20 },   // Ramp up to 20 users over 2 minutes
    { duration: '5m', target: 20 },   // Hold 20 users for 5 minutes
    { duration: '2m', target: 50 },   // Ramp up to 50 users
    { duration: '5m', target: 50 },   // Hold 50 users for 5 minutes
    { duration: '2m', target: 100 },  // Ramp up to 100 users
    { duration: '5m', target: 100 },  // Hold 100 users
    { duration: '2m', target: 0 },    // Ramp back down
  ],

  // Pass/Fail thresholds — test fails if these are breached
  thresholds: {
    http_req_duration: ['p(95)<3000'],  // 95% of requests must finish within 3s
    http_req_failed: ['rate<0.05'],     // Error rate must stay below 5%
    error_rate: ['rate<0.05'],
  },
};

const BASE_URL = 'https://main.3iafrica.com/';

export default function () {
  // Make the request
  const res = http.get(BASE_URL, {
    headers: {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
    },
    timeout: '30s',
  });

  // Record custom metrics
  responseTime.add(res.timings.duration);

  // Check the response
  const success = check(res, {
    'status is 200': (r) => r.status === 200,
    'response time < 5s': (r) => r.timings.duration < 5000,
  });

  errorRate.add(!success);

  // Think time — simulates a real user pausing between actions
  sleep(Math.random() * 3 + 1); // Random sleep between 1–4 seconds
}