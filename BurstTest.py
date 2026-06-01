import asyncio
import aiohttp
import time
from datetime import datetime
from collections import defaultdict
import statistics
import json


class LoadTester:
    def __init__(self, url, num_requests=8000):
        self.url = url
        self.num_requests = num_requests
        self.results = []
        self.status_codes = defaultdict(int)
        self.errors = []

    async def fetch(self, session, request_id):
        """Make a single HTTP request and record metrics"""
        start_time = time.time()
        
        try:
            async with session.get(
                self.url, 
                timeout=aiohttp.ClientTimeout(total=30), 
                ssl=False
            ) as response:
                await response.read()  # Read response body
                elapsed = time.time() - start_time
                
                result = {
                    'request_id': request_id,
                    'status_code': response.status,
                    'response_time': elapsed,
                    'success': response.status == 200
                }
                
                self.results.append(result)
                self.status_codes[response.status] += 1
                return result
                
        except asyncio.TimeoutError:
            return self._handle_timeout(request_id, start_time)
        except Exception as e:
            return self._handle_error(request_id, start_time, e)

    def _handle_timeout(self, request_id, start_time):
        """Handle timeout errors"""
        elapsed = time.time() - start_time
        self.errors.append(f"Request {request_id}: Timeout")
        self.status_codes['Timeout'] += 1
        
        return {
            'request_id': request_id,
            'status_code': 'Timeout',
            'response_time': elapsed,
            'success': False
        }

    def _handle_error(self, request_id, start_time, exception):
        """Handle general errors"""
        elapsed = time.time() - start_time
        self.errors.append(f"Request {request_id}: {str(exception)}")
        self.status_codes['Error'] += 1
        
        return {
            'request_id': request_id,
            'status_code': 'Error',
            'response_time': elapsed,
            'success': False,
            'error': str(exception)
        }

    async def run_load_test(self):
        """Execute load test with concurrent requests"""
        self._print_test_header()
        
        # Create connection pool with higher limits
        connector = aiohttp.TCPConnector(limit=1000, limit_per_host=1000)
        
        # Add headers to mimic a real browser
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        start_time = time.time()
        
        async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
            tasks = [self.fetch(session, i) for i in range(self.num_requests)]
            await asyncio.gather(*tasks)
        
        total_time = time.time() - start_time
        return total_time

    def _print_test_header(self):
        """Print test header information"""
        print(f"Starting load test on {self.url}")
        print(f"Total requests: {self.num_requests}")
        print("=" * 60)

    def generate_report(self, total_time):
        """Generate comprehensive load test report"""
        response_times = [r['response_time'] for r in self.results if 'response_time' in r]
        successful_requests = sum(1 for r in self.results if r.get('success', False))
        failed_requests = self.num_requests - successful_requests
        
        report = []
        report.extend(self._generate_header())
        report.extend(self._generate_performance_section(total_time, successful_requests, failed_requests))
        
        if response_times:
            report.extend(self._generate_response_time_section(response_times))
        
        report.extend(self._generate_status_code_section())
        report.extend(self._generate_error_section())
        report.append("=" * 60)
        
        return "\n".join(report)

    def _generate_header(self):
        """Generate report header"""
        return [
            "\n" + "=" * 60,
            "LOAD TEST REPORT",
            "=" * 60,
            f"Test Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Target URL: {self.url}",
            f"Total Requests: {self.num_requests}",
            ""
        ]

    def _generate_performance_section(self, total_time, successful_requests, failed_requests):
        """Generate performance metrics section"""
        return [
            "PERFORMANCE METRICS",
            "-" * 60,
            f"Total Test Duration: {total_time:.2f} seconds",
            f"Requests per Second: {self.num_requests / total_time:.2f}",
            f"Successful Requests: {successful_requests} ({successful_requests/self.num_requests*100:.1f}%)",
            f"Failed Requests: {failed_requests} ({failed_requests/self.num_requests*100:.1f}%)",
            ""
        ]

    def _generate_response_time_section(self, response_times):
        """Generate response time statistics section"""
        section = [
            "RESPONSE TIME STATISTICS",
            "-" * 60,
            f"Minimum Response Time: {min(response_times):.3f} seconds",
            f"Maximum Response Time: {max(response_times):.3f} seconds",
            f"Average Response Time: {statistics.mean(response_times):.3f} seconds",
            f"Median Response Time: {statistics.median(response_times):.3f} seconds"
        ]
        
        if len(response_times) > 1:
            section.append(f"Std Deviation: {statistics.stdev(response_times):.3f} seconds")
        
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
            f"50th Percentile (P50): {p50:.3f} seconds",
            f"90th Percentile (P90): {p90:.3f} seconds",
            f"95th Percentile (P95): {p95:.3f} seconds",
            f"99th Percentile (P99): {p99:.3f} seconds"
        ]

    def _generate_status_code_section(self):
        """Generate status code distribution section"""
        section = [
            "STATUS CODE DISTRIBUTION",
            "-" * 60
        ]
        
        for status, count in sorted(self.status_codes.items(), key=lambda x: str(x[0])):
            percentage = (count / self.num_requests) * 100
            section.append(f"{status}: {count} ({percentage:.1f}%)")
        
        section.append("")
        return section

    def _generate_error_section(self):
        """Generate error details section"""
        if not self.errors:
            return []
        
        if len(self.errors) <= 20:
            section = [
                "ERROR DETAILS (First 20)",
                "-" * 60
            ]
            for error in self.errors[:20]:
                section.append(f" - {error}")
            section.append("")
        else:
            section = [
                f"ERRORS: {len(self.errors)} total errors occurred",
                ""
            ]
        
        return section

    def save_report(self, report, filename="load_test_report.txt"):
        """Save report to file"""
        self._save_text_report(report, filename)
        self._save_json_report(filename)

    def _save_text_report(self, report, filename):
        """Save text report to file"""
        with open(filename, 'w') as f:
            f.write(report)
        print(f"\nReport saved to: {filename}")

    def _save_json_report(self, filename):
        """Save raw results as JSON"""
        # Also save raw results as JSON
        json_filename = filename.replace('.txt', '.json')
        
        data = {
            'url': self.url,
            'total_requests': self.num_requests,
            'results': self.results,
            'status_codes': dict(self.status_codes)
        }
        
        with open(json_filename, 'w') as f:
            json.dump(data, f, indent=2)
        
        print(f"Raw results saved to: {json_filename}")


async def main():
    # Configuration
    TARGET_URL = "http://gcbvoting.npontu.com/"  # Replace with your website URL
    NUM_REQUESTS = 7000
    
    # Create load tester instance
    tester = LoadTester(TARGET_URL, NUM_REQUESTS)
    
    # Run the load test
    total_time = await tester.run_load_test()
    
    # Generate and display report
    report = tester.generate_report(total_time)
    print(report)
    
    # Save report to file
    tester.save_report(report)


if __name__ == "__main__":
    print("Website Load Testing Tool")
    print("=" * 60)
    # Run the async main function
    asyncio.run(main())