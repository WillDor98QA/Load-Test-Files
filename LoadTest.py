import asyncio
import aiohttp
import time
from datetime import datetime
from collections import defaultdict
import statistics
import json
import random


class EnhancedLoadTester:
    def __init__(self, base_url, num_requests=150000, ramp_up_time=60, sustained_time=300):
        self.base_url = base_url
        self.num_requests = num_requests
        self.ramp_up_time = ramp_up_time  # seconds
        self.sustained_time = sustained_time  # seconds
        self.results = []
        self.status_codes = defaultdict(int)
        self.errors = []
        self.endpoint_performance = defaultdict(list)
        
        # Endpoints to test (customize based on your site)
        self.endpoints = [
            "/",
            # "/agenda/schedule",
            # "/agenda/speakers",
            # "/be-part-of-3i/partner-with-us",
            # "/be-part-of-3i/sponsors",
            # "/be-part-of-3i/exhibitor-listing",
            # "/be-part-of-3i/group-registration",
            # "/about/networking",
            # "/about/participating-organisations",
            # "/about/media",
            # "/about/faq",
            # "/connect/contact-us",
            # "/tickets",
            # "/login",
            # "/admin/login",
        ]

    async def fetch(self, session, request_id, endpoint=None):
        """Make a single HTTP request and record metrics"""
        if endpoint is None:
            endpoint = random.choice(self.endpoints)
        
        url = self.base_url.rstrip('/') + endpoint
        start_time = time.time()
        
        try:
            async with session.get(
                url, 
                timeout=aiohttp.ClientTimeout(total=30), 
                ssl=False,
                allow_redirects=True
            ) as response:
                await response.read()  # Read response body
                elapsed = time.time() - start_time
                
                result = {
                    'request_id': request_id,
                    'endpoint': endpoint,
                    'status_code': response.status,
                    'response_time': elapsed,
                    'success': response.status == 200,
                    'timestamp': datetime.now().isoformat()
                }
                
                self.results.append(result)
                self.status_codes[response.status] += 1
                self.endpoint_performance[endpoint].append(elapsed)
                return result
                
        except asyncio.TimeoutError:
            return self._handle_timeout(request_id, start_time, endpoint)
        except Exception as e:
            return self._handle_error(request_id, start_time, e, endpoint)

    def _handle_timeout(self, request_id, start_time, endpoint):
        """Handle timeout errors"""
        elapsed = time.time() - start_time
        self.errors.append(f"Request {request_id} ({endpoint}): Timeout after 30s")
        self.status_codes['Timeout'] += 1
        self.endpoint_performance[endpoint].append(elapsed)
        
        return {
            'request_id': request_id,
            'endpoint': endpoint,
            'status_code': 'Timeout',
            'response_time': elapsed,
            'success': False,
            'timestamp': datetime.now().isoformat()
        }

    def _handle_error(self, request_id, start_time, exception, endpoint):
        """Handle general errors"""
        elapsed = time.time() - start_time
        error_msg = f"Request {request_id} ({endpoint}): {str(exception)}"
        self.errors.append(error_msg)
        self.status_codes['Error'] += 1
        self.endpoint_performance[endpoint].append(elapsed)
        
        return {
            'request_id': request_id,
            'endpoint': endpoint,
            'status_code': 'Error',
            'response_time': elapsed,
            'success': False,
            'error': str(exception),
            'timestamp': datetime.now().isoformat()
        }

    async def run_ramp_up_test(self):
        """Execute ramp-up phase: gradually increase load"""
        print(f"\n{'='*60}")
        print("PHASE 1: RAMP-UP (Gradual Load Increase)")
        print(f"Duration: {self.ramp_up_time} seconds")
        print(f"{'='*60}")
        
        connector = aiohttp.TCPConnector(limit=1000, limit_per_host=1000)
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        # Calculate 30% of total requests for ramp-up phase
        ramp_up_requests = int(self.num_requests * 0.30)
        requests_per_second = ramp_up_requests / self.ramp_up_time
        phase_start = time.time()
        request_count = 0
        
        print(f"Target requests in ramp-up: {ramp_up_requests}")
        print(f"Target rate: {requests_per_second:.2f} req/sec")
        
        async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
            while request_count < ramp_up_requests:
                # Calculate how many requests should have been sent by now
                elapsed = time.time() - phase_start
                
                # Only run for the specified ramp_up_time, but complete all requests if we're still under
                if elapsed > self.ramp_up_time and request_count < ramp_up_requests:
                    # Allow some overflow to complete the target
                    pass
                
                # Create batch of concurrent requests
                remaining = ramp_up_requests - request_count
                batch_size = max(1, int(requests_per_second / 10))  # Send in small batches
                batch_size = min(batch_size, remaining)  # Don't exceed remaining requests
                
                tasks = [
                    self.fetch(session, request_count + i)
                    for i in range(batch_size)
                ]
                await asyncio.gather(*tasks)
                request_count += batch_size
                
                # Control request rate to match target rate
                await asyncio.sleep(0.05)
                
                # Progress update
                if request_count % 1000 == 0:
                    elapsed = time.time() - phase_start
                    actual_rate = request_count / elapsed if elapsed > 0 else 0
                    print(f"  Ramp-up progress: {request_count}/{ramp_up_requests} requests ({actual_rate:.2f} req/sec)")
        
        return ramp_up_requests

    async def run_sustained_load_test(self, ramp_up_requests):
        """Execute sustained load phase: maintain peak load"""
        print(f"\n{'='*60}")
        print("PHASE 2: SUSTAINED LOAD (Peak Load)")
        print(f"Duration: {self.sustained_time} seconds")
        print(f"{'='*60}")
        
        connector = aiohttp.TCPConnector(limit=1000, limit_per_host=1000)
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        sustained_requests = self.num_requests - ramp_up_requests
        requests_per_second = sustained_requests / self.sustained_time
        phase_start = time.time()
        request_count = 0
        
        print(f"Target requests in sustained phase: {sustained_requests}")
        print(f"Target rate: {requests_per_second:.2f} req/sec")
        
        async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
            while request_count < sustained_requests:
                # Create burst of concurrent requests
                remaining = sustained_requests - request_count
                batch_size = max(1, int(requests_per_second / 5))  # Send in batches
                batch_size = min(batch_size, remaining)  # Don't exceed remaining requests
                
                tasks = [
                    self.fetch(session, ramp_up_requests + request_count + i)
                    for i in range(batch_size)
                ]
                await asyncio.gather(*tasks)
                request_count += batch_size
                
                # Control request rate
                await asyncio.sleep(0.02)
                
                # Progress update
                if request_count % 2000 == 0:
                    elapsed = time.time() - phase_start
                    actual_rate = request_count / elapsed if elapsed > 0 else 0
                    print(f"  Sustained progress: {request_count}/{sustained_requests} requests ({actual_rate:.2f} req/sec)")
        
        return request_count

    async def run_full_load_test(self):
        """Execute complete load test with ramp-up and sustained phases"""
        self._print_test_header()
        
        total_start = time.time()
        
        # Phase 1: Ramp-up
        ramp_up_requests = await self.run_ramp_up_test()
        
        # Phase 2: Sustained load
        sustained_requests = await self.run_sustained_load_test(ramp_up_requests)
        
        total_time = time.time() - total_start
        return total_time

    def _print_test_header(self):
        """Print test header information"""
        print(f"\n{'='*60}")
        print("NATIONAL-SCALE LOAD TEST")
        print(f"{'='*60}")
        print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Target URL: {self.base_url}")
        print(f"Total Requests: {self.num_requests}")
        print(f"Endpoints: {', '.join(self.endpoints)}")
        print(f"Test Phases: Ramp-up ({self.ramp_up_time}s) + Sustained ({self.sustained_time}s)")
        print(f"{'='*60}\n")

    def generate_report(self, total_time):
        """Generate comprehensive load test report"""
        response_times = [r['response_time'] for r in self.results if 'response_time' in r]
        successful_requests = sum(1 for r in self.results if r.get('success', False))
        failed_requests = len(self.results) - successful_requests
        
        report = []
        report.extend(self._generate_header(total_time, successful_requests, failed_requests))
        
        if response_times:
            report.extend(self._generate_response_time_section(response_times))
        
        report.extend(self._generate_endpoint_performance_section())
        report.extend(self._generate_status_code_section())
        report.extend(self._generate_error_section())
        report.extend(self._generate_recommendations())
        report.append("=" * 60)
        
        return "\n".join(report)

    def _generate_header(self, total_time, successful_requests, failed_requests):
        """Generate report header with key metrics"""
        return [
            "\n" + "=" * 60,
            "LOAD TEST REPORT - NATIONAL SCALE ANALYSIS",
            "=" * 60,
            f"Test Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Target URL: {self.base_url}",
            f"Total Requests: {len(self.results)}",
            f"Total Test Duration: {total_time:.2f} seconds",
            f"Requests per Second (Avg): {len(self.results) / total_time:.2f}",
            f"Successful Requests: {successful_requests} ({successful_requests/len(self.results)*100:.1f}%)",
            f"Failed Requests: {failed_requests} ({failed_requests/len(self.results)*100:.1f}%)",
            ""
        ]

    def _generate_response_time_section(self, response_times):
        """Generate response time statistics section"""
        section = [
            "RESPONSE TIME STATISTICS (Overall)",
            "-" * 60,
            f"Minimum Response Time: {min(response_times):.3f}s",
            f"Maximum Response Time: {max(response_times):.3f}s",
            f"Average Response Time: {statistics.mean(response_times):.3f}s",
            f"Median Response Time: {statistics.median(response_times):.3f}s"
        ]
        
        if len(response_times) > 1:
            section.append(f"Std Deviation: {statistics.stdev(response_times):.3f}s")
        
        section.extend(self._calculate_percentiles(response_times))
        section.append("")
        
        return section

    def _calculate_percentiles(self, response_times):
        """Calculate and format percentile statistics"""
        sorted_times = sorted(response_times)
        
        # Percentiles
        p50 = sorted_times[int(len(sorted_times) * 0.50)]
        p90 = sorted_times[int(len(sorted_times) * 0.90)]
        p95 = sorted_times[int(len(sorted_times) * 0.95)]
        p99 = sorted_times[int(len(sorted_times) * 0.99)]
        
        return [
            f"P50 (50th Percentile): {p50:.3f}s",
            f"P90 (90th Percentile): {p90:.3f}s",
            f"P95 (95th Percentile): {p95:.3f}s",
            f"P99 (99th Percentile): {p99:.3f}s"
        ]

    def _generate_endpoint_performance_section(self):
        """Generate per-endpoint performance metrics"""
        if not self.endpoint_performance:
            return []
        
        section = [
            "ENDPOINT PERFORMANCE BREAKDOWN",
            "-" * 60
        ]
        
        for endpoint, times in sorted(self.endpoint_performance.items()):
            if not times:
                continue
            
            avg_time = statistics.mean(times)
            max_time = max(times)
            min_time = min(times)
            success_rate = sum(1 for r in self.results if r.get('endpoint') == endpoint and r.get('success')) / len(times) * 100 if times else 0
            
            section.append(f"\n{endpoint}")
            section.append(f"  Requests: {len(times)}")
            section.append(f"  Avg Response Time: {avg_time:.3f}s")
            section.append(f"  Min/Max: {min_time:.3f}s / {max_time:.3f}s")
            section.append(f"  Success Rate: {success_rate:.1f}%")
        
        section.append("")
        return section

    def _generate_status_code_section(self):
        """Generate status code distribution section"""
        section = [
            "STATUS CODE DISTRIBUTION",
            "-" * 60
        ]
        
        total_requests = len(self.results)
        for status, count in sorted(self.status_codes.items(), key=lambda x: str(x[0])):
            percentage = (count / total_requests) * 100
            section.append(f"{status}: {count} ({percentage:.1f}%)")
        
        section.append("")
        return section

    def _generate_error_section(self):
        """Generate error details section"""
        if not self.errors:
            return []
        
        section = [
            "ERROR SUMMARY",
            "-" * 60,
            f"Total Errors: {len(self.errors)}"
        ]
        
        if len(self.errors) <= 20:
            section.append("\nDetailed Errors (First 20):")
            for error in self.errors[:20]:
                section.append(f"  - {error}")
        else:
            section.append(f"\nShowing first 20 of {len(self.errors)} errors:")
            for error in self.errors[:20]:
                section.append(f"  - {error}")
            section.append(f"\n... and {len(self.errors) - 20} more errors")
        
        section.append("")
        return section

    def _generate_recommendations(self):
        """Generate optimization recommendations based on results"""
        section = [
            "RECOMMENDATIONS FOR NATIONAL-SCALE DEPLOYMENT",
            "-" * 60
        ]
        
        total_requests = len(self.results)
        successful = sum(1 for r in self.results if r.get('success'))
        success_rate = successful / total_requests if total_requests > 0 else 0
        
        response_times = [r['response_time'] for r in self.results if 'response_time' in r]
        avg_response = statistics.mean(response_times) if response_times else 0
        p99_response = sorted(response_times)[int(len(response_times) * 0.99)] if response_times else 0
        
        recommendations = []
        
        # Success rate recommendations
        if success_rate < 0.95:
            recommendations.append(f"⚠ Success rate is {success_rate*100:.1f}%. Target: >99.5%")
            recommendations.append("  - Increase server capacity or optimize database queries")
            recommendations.append("  - Review error logs for specific failure patterns")
        
        # Response time recommendations
        if avg_response > 1.0:
            recommendations.append(f"⚠ Average response time is {avg_response:.3f}s. Consider <500ms")
            recommendations.append("  - Optimize backend code and database")
            recommendations.append("  - Implement caching (Redis, CDN)")
        
        if p99_response > 3.0:
            recommendations.append(f"⚠ P99 response time is {p99_response:.3f}s. Spikes detected")
            recommendations.append("  - Investigate slow endpoint patterns")
            recommendations.append("  - Add database connection pooling")
        
        # Timeout recommendations
        timeout_count = self.status_codes.get('Timeout', 0)
        if timeout_count > 0:
            recommendations.append(f"⚠ {timeout_count} timeouts detected")
            recommendations.append("  - Increase timeout thresholds or improve server performance")
        
        if not recommendations:
            recommendations.append("✓ System performing well under load")
            recommendations.append("  - Continue monitoring in production")
            recommendations.append("  - Re-test after any major changes")
        
        section.extend(recommendations)
        section.append("")
        
        return section

    def save_report(self, report, filename="load_test_report.txt"):
        """Save report to file"""
        self._save_text_report(report, filename)
        self._save_json_report(filename)

    def _save_text_report(self, report, filename):
        """Save text report to file"""
        with open(filename, 'w') as f:
            f.write(report)
        print(f"\n✓ Report saved to: {filename}")

    def _save_json_report(self, filename):
        """Save raw results as JSON for further analysis"""
        json_filename = filename.replace('.txt', '.json')
        
        data = {
            'url': self.base_url,
            'total_requests': len(self.results),
            'endpoints': self.endpoints,
            'results': self.results,
            'status_codes': dict(self.status_codes),
            'endpoint_performance_summary': {
                endpoint: {
                    'count': len(times),
                    'avg': statistics.mean(times) if times else 0,
                    'min': min(times) if times else 0,
                    'max': max(times) if times else 0
                }
                for endpoint, times in self.endpoint_performance.items()
            }
        }
        
        with open(json_filename, 'w') as f:
            json.dump(data, f, indent=2)
        
        print(f"✓ Raw results saved to: {json_filename}")


async def main():
    # ===== CONFIGURATION =====
    TARGET_URL = "https://gcbverified.npontu.com/"  # Replace with your website URL
    TOTAL_REQUESTS = 100000  # Total number of concurrent requests to simulate
    RAMP_UP_TIME = 60  # Seconds to gradually increase load
    SUSTAINED_TIME = 300  # Seconds to maintain peak load
    
    # Create enhanced load tester instance
    tester = EnhancedLoadTester(
        base_url=TARGET_URL,
        num_requests=TOTAL_REQUESTS,
        ramp_up_time=RAMP_UP_TIME,
        sustained_time=SUSTAINED_TIME
    )
    
    # Run the load test
    total_time = await tester.run_full_load_test()
    
    # Generate and display report
    report = tester.generate_report(total_time)
    print(report)
    
    # Save report to file
    tester.save_report(report, filename="national_scale_load_test.txt")


if __name__ == "__main__":
    asyncio.run(main())