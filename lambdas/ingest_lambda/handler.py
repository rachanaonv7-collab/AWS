import requests
import re
from bs4 import BeautifulSoup
from datetime import datetime, timezone
import boto3
import json

# ---------- CONFIG ----------
BLS_URL = "https://download.bls.gov/pub/time.series/pr/"
S3_BUCKET = "rearc-bls-pr-data-racks"
S3_BLS_PREFIX = "bls/pr/"
JSON_PREFIX = "api/population_data.json"

HEADERS = {
    "User-Agent": "Rearc-Data-Quest/1.0 (contact: productivity@bls.gov)"
}

s3 = boto3.client("s3")

# ---------- LAMBDA ENTRY ----------
def handler(event, context):
    print("🚀 Ingestion Lambda started")

    # -----------------------------
    # PART 1: BLS → S3 SYNC
    # -----------------------------
    response = requests.get(BLS_URL, headers=HEADERS)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    pre = soup.find("pre")

    source_files = {}

    for a in pre.find_all("a", href=True):
        filename = a.text.strip()
        if not filename.startswith("pr."):
            continue

        line = a.previous_sibling.strip()
        match = re.search(
            r"(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2})\s+(AM|PM)",
            line
        )

        if match:
            date_str, time_str, ampm = match.groups()
            source_files[filename] = datetime.strptime(
                f"{date_str} {time_str} {ampm}",
                "%m/%d/%Y %I:%M %p"
            ).replace(tzinfo=timezone.utc)

    print(f"Found {len(source_files)} source files")

    # Fetch S3 state
    s3_files = {}
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=S3_BLS_PREFIX):
        for obj in page.get("Contents", []):
            fname = obj["Key"].split("/")[-1]
            s3_files[fname] = obj["LastModified"].astimezone(timezone.utc)

    added, updated, skipped, deleted = [], [], [], []

    for fname, src_time in source_files.items():
        s3_time = s3_files.get(fname)
        file_url = f"{BLS_URL}{fname}"
        s3_key = f"{S3_BLS_PREFIX}{fname}"

        if not s3_time:
            s3.put_object(
                Bucket=S3_BUCKET,
                Key=s3_key,
                Body=requests.get(file_url, headers=HEADERS).content
            )
            added.append(fname)

        elif src_time > s3_time:
            s3.put_object(
                Bucket=S3_BUCKET,
                Key=s3_key,
                Body=requests.get(file_url, headers=HEADERS).content
            )
            updated.append(fname)
        else:
            skipped.append(fname)

    for fname in s3_files:
        if fname not in source_files:
            s3.delete_object(
                Bucket=S3_BUCKET,
                Key=f"{S3_BLS_PREFIX}{fname}"
            )
            deleted.append(fname)

    print("SYNC SUMMARY")
    print("Added:", added)
    print("Updated:", updated)
    print("Deleted:", deleted)
    print("Unchanged:", skipped)

    # -----------------------------
    # PART 2: API → S3 JSON
    # -----------------------------
    API_URL = (
        "https://honolulu-api.datausa.io/tesseract/data.jsonrecords"
        "?cube=acs_yg_total_population_1"
        "&drilldowns=Year%2CNation"
        "&measures=Population"
    )

    api_resp = requests.get(API_URL)
    api_resp.raise_for_status()

    api_data = api_resp.json()

    s3.put_object(
        Bucket=S3_BUCKET,
        Key=JSON_PREFIX,
        Body=json.dumps(api_data, indent=2),
        ContentType="application/json"
    )

    print("✅ API data written to S3")

    return {"status": "success"}
