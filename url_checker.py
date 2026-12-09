
import requests
import csv
import os
import time
import logging

from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.exceptions import (
    Timeout,
    SSLError,
    ConnectionError,
    TooManyRedirects,
    RequestException
)

# ==========================================
# CONFIGURATION
# ==========================================

INPUT_FILE = "urls.txt"

LOG_DIR = "logs"
REPORT_DIR = "reports"

HISTORY_FILE = os.path.join(LOG_DIR, "url_check_history.csv")
LOG_FILE = os.path.join(LOG_DIR, "url_checker.log")
LATEST_REPORT = os.path.join(REPORT_DIR, "latest_report.csv")

TIMEOUT = 10
MAX_RETRIES = 3
RETRY_DELAY = 2
MAX_WORKERS = 10

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; URLChecker/2.0)"
}

FIELDNAMES = [
    "Timestamp",
    "URL",
    "Final URL",
    "Status",
    "Classification",
    "HTTP Status Code",
    "Response Time (seconds)",
    "Attempts",
    "Remarks"
]


# ==========================================
# INITIALIZATION
# ==========================================

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


# ==========================================
# CSV FUNCTIONS
# ==========================================

def save_csv(filename, results, append=False):

    file_exists = os.path.exists(filename)

    mode = "a" if append else "w"

    with open(filename, mode, newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=FIELDNAMES
        )

        if not append or not file_exists or os.path.getsize(filename) == 0:
            writer.writeheader()

        writer.writerows(results)


# ==========================================
# URL CHECKER
# ==========================================

def check_url(url):

    result = {
        "Timestamp": "",
        "URL": url,
        "Final URL": "",
        "Status": "FAILED",
        "Classification": "UNKNOWN",
        "HTTP Status Code": "",
        "Response Time (seconds)": "",
        "Attempts": 0,
        "Remarks": ""
    }

    for attempt in range(1, MAX_RETRIES + 1):

        result["Attempts"] = attempt
        timestamp = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

        start_time = time.time()

        try:

            response = requests.get(
                url,
                headers=HEADERS,
                timeout=TIMEOUT,
                allow_redirects=True
            )

            elapsed = round(time.time() - start_time, 2)

            result.update({
                "Timestamp": timestamp,
                "Final URL": response.url,
                "HTTP Status Code": response.status_code,
                "Response Time (seconds)": elapsed,
                "Attempts": attempt
            })

            if 200 <= response.status_code < 400:

                result["Status"] = "ACCESSIBLE"
                result["Classification"] = "SUCCESS"

            elif response.status_code == 401:
                result["Status"] = "RESTRICTED"
                result["Classification"] = "UNAUTHORIZED"

            elif response.status_code == 403:
                result["Status"] = "RESTRICTED"
                result["Classification"] = "FORBIDDEN"

            elif response.status_code == 404:
                result["Status"] = "HTTP_ERROR"
                result["Classification"] = "NOT_FOUND"

            elif response.status_code == 429:
                result["Status"] = "HTTP_ERROR"
                result["Classification"] = "RATE_LIMITED"

            elif 400 <= response.status_code < 500:
                result["Status"] = "HTTP_ERROR"
                result["Classification"] = "CLIENT_ERROR"

            elif 500 <= response.status_code < 600:
                result["Status"] = "HTTP_ERROR"
                result["Classification"] = "SERVER_ERROR"

            else:
                result["Status"] = "HTTP_ERROR"
                result["Classification"] = "UNEXPECTED_STATUS"

            result["Remarks"] = response.reason

            # Retry server errors and rate limits.
            if result["Status"] == "HTTP_ERROR" and attempt < MAX_RETRIES:

                if result["Classification"] in (
                    "SERVER_ERROR",
                    "RATE_LIMITED"
                ):
                    time.sleep(RETRY_DELAY * attempt)
                    continue

            break

        except Timeout:
            classification = "TIMEOUT"
            remarks = "Request timed out"

        except SSLError as e:
            classification = "SSL_ERROR"
            remarks = str(e)

        except TooManyRedirects as e:
            classification = "REDIRECT_ERROR"
            remarks = str(e)

        except ConnectionError as e:

            error_text = str(e).lower()

            if any(term in error_text for term in (
                "name resolution",
                "getaddrinfo failed",
                "temporary failure in name resolution",
                "nodename nor servname provided",
                "name or service not known"
            )):
                classification = "DNS_ERROR"

            else:
                classification = "CONNECTION_ERROR"

            remarks = str(e)

        except RequestException as e:
            classification = "REQUEST_ERROR"
            remarks = str(e)

        elapsed = round(time.time() - start_time, 2)

        result.update({
            "Timestamp": timestamp,
            "Status": "FAILED",
            "Classification": classification,
            "Response Time (seconds)": elapsed,
            "Remarks": remarks
        })

        logging.warning(
            "%s | %s | Attempt %s/%s | %s",
            url,
            classification,
            attempt,
            MAX_RETRIES,
            remarks
        )

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_DELAY * attempt)

    logging.info(
        "%s | Final Status: %s | Classification: %s | Attempts: %s",
        url,
        result["Status"],
        result["Classification"],
        result["Attempts"]
    )

    return result


# ==========================================
# MAIN PROGRAM
# ==========================================

def main():

    print("\n================================")
    print("       URL CHECKER v2.0")
    print("================================\n")

    try:

        with open(INPUT_FILE, "r", encoding="utf-8") as file:

            urls = [
                line.strip()
                for line in file
                if line.strip()
                and not line.strip().startswith("#")
            ]

    except FileNotFoundError:

        print(f"ERROR: {INPUT_FILE} not found.")
        return

    if not urls:

        print("No URLs found.")
        return

    print(f"Total URLs: {len(urls)}")
    print(f"Maximum retries: {MAX_RETRIES}")
    print(f"Timeout: {TIMEOUT} seconds")
    print("\nStarting checks...\n")

    results = []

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
                f"{result['Classification']} | "
                f"{result['URL']} | "
                f"HTTP: {result['HTTP Status Code']} | "
                f"Attempts: {result['Attempts']}"
            )

    # Save historical records (append mode)
    save_csv(HISTORY_FILE, results, append=True)

    # Save latest run only (overwrite mode)
    save_csv(LATEST_REPORT, results, append=False)

    # ======================================
    # SUMMARY
    # ======================================

    total = len(results)

    accessible = sum(
        1 for r in results
        if r["Status"] == "ACCESSIBLE"
    )

    restricted = sum(
        1 for r in results
        if r["Status"] == "RESTRICTED"
    )

    http_errors = sum(
        1 for r in results
        if r["Status"] == "HTTP_ERROR"
    )

    failed = sum(
        1 for r in results
        if r["Status"] == "FAILED"
    )

    print("\n================================")
    print("          SUMMARY")
    print("================================")

    print(f"Total URLs:       {total}")
    print(f"Accessible:      {accessible}")
    print(f"Restricted:      {restricted}")
    print(f"HTTP Errors:     {http_errors}")
    print(f"Failed:          {failed}")

    print("================================")

    print(f"\nHistorical Log: {HISTORY_FILE}")
    print(f"Latest Report:  {LATEST_REPORT}")
    print(f"Activity Log:   {LOG_FILE}")

    print("\nURL checking completed.\n")


if __name__ == "__main__":
    main()
