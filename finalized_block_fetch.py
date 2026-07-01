from web3 import Web3
import asyncio
import csv
import os
import time


HTTP_URL = "https://eth-mainnet.g.alchemy.com/v2/qaaOJVFEBs_yHzbX7FVv-"

w3 = Web3(Web3.HTTPProvider(HTTP_URL))

if not w3.is_connected():
    print("[!] Connection failed")
    raise SystemExit(1)

print("[+] Connected to Ethereum\n")

# ==============================
# CONFIG
# ==============================
START_BLOCK = 24793745
END_BLOCK = 24797327
CSV_FILE = "finalized_blocks_3.csv"

CONCURRENT_REQUESTS = 30
FETCH_RETRIES = 3
RETRY_DELAY = 1
BATCH_PAUSE_SECONDS = 1


# ==============================
# CSV HELPERS
# ==============================
def init_csv_file():
    file_exists = os.path.exists(CSV_FILE)
    file_is_empty = (not file_exists) or os.path.getsize(CSV_FILE) == 0

    if file_is_empty:
        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "block_number", "block_hash", "parent_hash"])


def append_rows(rows):
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(rows)


# ==============================
# BLOCK FETCH
# ==============================
def fetch_block_sync(block_number):
    for attempt in range(1, FETCH_RETRIES + 1):
        try:
            block = w3.eth.get_block(block_number)
            timestamp = time.strftime(
                "%Y-%m-%d %H:%M:%S",
                time.localtime(block.timestamp),
            )

            hash_ = block.hash.hex()
            parent = block.parentHash.hex()

            print(f"[+] Block {block_number} -> {hash_}")
            return [timestamp, block_number, hash_, parent]
        except Exception as e:
            print(
                f"[!] Error fetching block {block_number} "
                f"(attempt {attempt}/{FETCH_RETRIES}): {e}"
            )
            if attempt < FETCH_RETRIES:
                time.sleep(RETRY_DELAY)

    return None


async def fetch_block(block_number, semaphore):
    async with semaphore:
        return await asyncio.to_thread(fetch_block_sync, block_number)


async def process_batch(block_numbers, semaphore):
    tasks = [fetch_block(block_number, semaphore) for block_number in block_numbers]
    results = await asyncio.gather(*tasks)
    rows = [row for row in results if row is not None]

    if rows:
        rows.sort(key=lambda row: row[1])
        await asyncio.to_thread(append_rows, rows)
        print(f"[+] Saved {len(rows)} block(s) to {CSV_FILE}")


# ==============================
# MAIN
# ==============================
async def main():
    init_csv_file()
    semaphore = asyncio.Semaphore(CONCURRENT_REQUESTS)

    total_blocks = END_BLOCK - START_BLOCK + 1
    print(
        f"[+] Fetching {total_blocks} blocks "
        f"with concurrency {CONCURRENT_REQUESTS}\n"
    )

    for batch_start in range(START_BLOCK, END_BLOCK + 1, CONCURRENT_REQUESTS):
        batch_end = min(batch_start + CONCURRENT_REQUESTS - 1, END_BLOCK)
        batch_numbers = range(batch_start, batch_end + 1)

        print(f"[+] Processing batch {batch_start} -> {batch_end}")
        await process_batch(batch_numbers, semaphore)

        if batch_end < END_BLOCK:
            print(f"[+] Waiting {BATCH_PAUSE_SECONDS} second before next batch")
            await asyncio.sleep(BATCH_PAUSE_SECONDS)

    print("\n[+] Block range fetch completed!")


if __name__ == "__main__":
    asyncio.run(main())
