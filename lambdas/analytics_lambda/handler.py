import boto3
import pandas as pd
import json

S3_BUCKET = "rearc-bls-pr-data-racks"

s3 = boto3.client("s3")

def handler(event, context):
    print("📊 Report Lambda triggered")

    # Load BLS data
    bls_obj = s3.get_object(
        Bucket=S3_BUCKET,
        Key="bls/pr/pr.data.0.Current"
    )
    bls_df = pd.read_csv(bls_obj["Body"], sep="\t")
    bls_df.columns = bls_df.columns.str.strip()
    bls_df = bls_df.apply(
        lambda c: c.str.strip() if c.dtype == "object" else c
    )

    # Load population JSON
    pop_obj = s3.get_object(
        Bucket=S3_BUCKET,
        Key="api/population_data.json"
    )
    pop_json = json.loads(pop_obj["Body"].read())
    pop_df = pd.DataFrame(pop_json["data"])
    pop_df["year"] = pop_df["Year"].astype(int)
    pop_df["Population"] = pop_df["Population"].astype(int)

    # Final report
    filtered = bls_df[
        (bls_df["series_id"] == "PRS30006032") &
        (bls_df["period"] == "Q01")
    ][["series_id", "year", "period", "value"]]

    final = filtered.merge(
        pop_df[["year", "Population"]],
        on="year",
        how="inner"
    )

    print("FINAL REPORT")
    print(final.to_string(index=False))

    return {"rows": len(final)}
