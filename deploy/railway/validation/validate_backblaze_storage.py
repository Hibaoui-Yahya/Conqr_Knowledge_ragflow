"""PHASE H — Backblaze B2 object-storage validation. STATUS: NOT YET EXECUTED.

Confirms the bucket-restricted B2 Application Key can do exactly what RAGFlow
needs (list / read / write / delete), using the SAME boto3 client config RAGFlow
builds in rag/utils/s3_conn.py — so a pass here means RAGFlow's storage layer
will work against B2. Also the "aws s3 ls equivalent" smoke from the setup docs.

Requires: pip install boto3. Env (same names RAGFlow's s3: block consumes):
  S3_ENDPOINT, S3_REGION, S3_BUCKET, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY
  S3_PREFIX_PATH (default ragflow), S3_ADDRESSING_STYLE (default path),
  S3_SIGNATURE_VERSION (default s3v4)
Optional:
  B2_EXPECT_DELETE=true  exercise + ASSERT hard delete (needs deleteFiles capability).
                         Set this for the production-staging bucket; set it for the
                         production bucket ONLY if hard physical deletion is the
                         chosen policy. When unset/false, delete is NOT validated
                         (read/write only) and the probe object is cleaned up
                         best-effort.
  S3_VERIFY_KEY=<key>    assert a RAGFlow-uploaded object exists (persistence check)
"""

from __future__ import annotations

import os
import sys

from _harness import Checks

ENDPOINT = os.environ.get("S3_ENDPOINT", "")
REGION = os.environ.get("S3_REGION", "")
BUCKET = os.environ.get("S3_BUCKET", "")
PREFIX = os.environ.get("S3_PREFIX_PATH", "ragflow")
ADDRESSING = os.environ.get("S3_ADDRESSING_STYLE", "path")
SIGVER = os.environ.get("S3_SIGNATURE_VERSION", "s3v4")
TEST_KEY = f"{PREFIX}/_conqr_validate/_probe.txt"


def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        aws_access_key_id=os.environ["S3_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"],
        region_name=REGION or None,
        endpoint_url=ENDPOINT or None,
        config=Config(signature_version=SIGVER, s3={"addressing_style": ADDRESSING}),
    )


def main() -> None:
    if not (ENDPOINT and BUCKET and os.environ.get("S3_ACCESS_KEY_ID") and os.environ.get("S3_SECRET_ACCESS_KEY")):
        print("set S3_ENDPOINT, S3_REGION, S3_BUCKET, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY")
        sys.exit(2)
    try:
        s3 = _client()
    except Exception as exc:  # noqa: BLE001
        print(f"boto3 unavailable or misconfigured: {exc!r}  (pip install boto3)")
        sys.exit(2)

    c = Checks("Backblaze B2 storage")

    # 1. list bucket / head bucket (listBuckets/listFiles capability)
    c.check("head_bucket (bucket exists + key can access)", lambda: (
        s3.head_bucket(Bucket=BUCKET) is not None, f"bucket={BUCKET}",
    ))

    # 2. write (writeFiles)
    c.check("put_object under prefix (write)", lambda: (
        s3.put_object(Bucket=BUCKET, Key=TEST_KEY, Body=b"conqr-b2-probe") is not None, TEST_KEY,
    ))

    # 3. read (readFiles)
    def read_back():
        body = s3.get_object(Bucket=BUCKET, Key=TEST_KEY)["Body"].read()
        return body == b"conqr-b2-probe", f"{len(body)} bytes round-tripped"

    c.check("get_object (read round-trip)", read_back)

    # 4. list with prefix (listFiles)
    def listing():
        resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"{PREFIX}/_conqr_validate/")
        keys = [o["Key"] for o in resp.get("Contents", [])]
        return TEST_KEY in keys, f"listed {len(keys)} object(s) under prefix"

    c.check("list_objects_v2 (list)", listing)

    # 5. optional: a known RAGFlow-uploaded object survives (persistence)
    verify_key = os.environ.get("S3_VERIFY_KEY")
    if verify_key:
        c.check("RAGFlow-uploaded object exists (persistence)", lambda: (
            s3.head_object(Bucket=BUCKET, Key=verify_key) is not None, verify_key,
        ))

    # 6. delete validation — ONLY when the chosen policy expects hard delete.
    expect_delete = os.environ.get("B2_EXPECT_DELETE", "").strip().lower() in {"true", "1", "yes"}
    if expect_delete:
        def delete():
            s3.delete_object(Bucket=BUCKET, Key=TEST_KEY)
            try:
                s3.head_object(Bucket=BUCKET, Key=TEST_KEY)
                return False, "object still present after delete (deleteFiles missing or policy mismatch)"
            except Exception:  # noqa: BLE001 - 404 expected
                return True, "object gone after delete (hard-delete policy verified)"

        c.check("delete_object (B2_EXPECT_DELETE=true)", delete)
    else:
        print("  [skip] delete validation (B2_EXPECT_DELETE not set) — read/write only.")
        # Best-effort cleanup so the probe doesn't linger; never fails the run.
        try:
            s3.delete_object(Bucket=BUCKET, Key=TEST_KEY)
        except Exception:  # noqa: BLE001
            print("  note: probe object left in bucket (no deleteFiles capability) — remove _conqr_validate/ manually")

    print("\nNOTE: 'unpublish' in ConqrAI is a lifecycle_state change (object RETAINED, "
          "hidden by the Gateway lifecycle filter). Only a hard document DELETE calls "
          "S3 delete_object (rag/utils/s3_conn.py:rm).")
    c.summary_and_exit()


if __name__ == "__main__":
    main()
