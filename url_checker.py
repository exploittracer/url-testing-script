
import requests
import csv
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# Configuration
INPUT_FILE = "urls.txt"
OUTPUT_FILE = "url_check_results.csv"
TIMEOUT = 10  # Seconds before request times out
MAX_WORKERS = 10  # Number of URLs checked simultaneously

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; URLChecker/1.0)"
}


def check_url(url):
    """Check whether a URL is accessible."""

    try:
        start_time = time.time()

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT,
            allow_redirects=True
        )

        elapsed = round(time.time() - start_time, 2)

        return {
            "URL": url,
            "Status": "ACCESSIBLE" if response.status_code < 400 else "ERROR",
            "HTTP Status Code": response.status_code,
            "Response Time (seconds)": elapsed,
            "Final URL": response.url,
            "Checked At": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Remarks": response.reason
        }

    except requests.exceptions.Timeout:
        remarks = "Connection timed out"

    except requests.exceptions.SSLError:
        remarks = "SSL certificate error"

    except requests.exceptions.ConnectionError:
        remarks = "Connection failed"

    except requests.exceptions.RequestException as e:
        remarks = str(e)

    return {
        "URL": url,
        "Status": "NOT ACCESSIBLE",
        "HTTP Status Code": "",
        "Response Time (seconds)": "",
        "Final URL": "",
        "Checked At": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Remarks": remarks
    }


def main():

    # Read URLs from text file
    try:
        with open(INPUT_FILE, "r", encoding="utf-8") as file:
            urls = [
                line.strip()
                for line in file
                if line.strip() and not line.strip().startswith("#")
            ]

    except FileNotFoundError:
        print(f"Error: {INPUT_FILE} not found.")
        return

    if not urls:
        print("No URLs found in the text file.")
        return

    print(f"\nStarting URL checks: {len(urls)} URLs\n")

    results = []

    # Check URLs simultaneously
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:

        futures = {
            executor.submit(check_url, url): url
            for url in urls
        }

        for future in as_completed(futures):
            result = future.result()
            results.append(result)

            print(
                f"[{result['Status']}] "
                f"{result['URL']} "
                f"({result['HTTP Status Code']})"
            )

    # Save results to CSV
    fieldnames = [
        "URL",
        "Status",
        "HTTP Status Code",
        "Response Time (seconds)",
        "Final URL",
        "Checked At",
        "Remarks"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    accessible = sum(
        1 for result in results
        if result["Status"] == "ACCESSIBLE"
    )

    inaccessible = len(results) - accessible

    print("\n========== SUMMARY ==========")
    print(f"Total URLs:       {len(results)}")
    print(f"Accessible:      {accessible}")
    print(f"Not Accessible:  {inaccessible}")
    print("=============================")

    print(f"\nResults saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
