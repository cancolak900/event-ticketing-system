"""Creates the table and bucket in local emulators. Deployed resources come from CloudFormation."""
from botocore.exceptions import ClientError

from app import media, store
from app.config import get_settings


def main() -> None:
    s = get_settings()
    if not (s.dynamodb_endpoint and s.s3_endpoint):
        raise SystemExit("refusing to run without local endpoints")
    text = lambda *names: [{"AttributeName": n, "AttributeType": "S"} for n in names]
    keys = lambda h, r: [{"AttributeName": h, "KeyType": "HASH"}, {"AttributeName": r, "KeyType": "RANGE"}]
    try:
        store._table().meta.client.create_table(
            TableName=s.catalog_table, BillingMode="PAY_PER_REQUEST", KeySchema=keys("pk", "sk"),
            AttributeDefinitions=text("pk", "sk", "gsi1pk", "gsi1sk"),
            GlobalSecondaryIndexes=[{"IndexName": store.ORGANIZER_INDEX, "KeySchema": keys("gsi1pk", "gsi1sk"),
                                     "Projection": {"ProjectionType": "ALL"}}])
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceInUseException":
            raise
    try:
        media._s3().create_bucket(Bucket=s.media_bucket,
                                  CreateBucketConfiguration={"LocationConstraint": s.aws_region})
    except ClientError as e:
        if e.response["Error"]["Code"] != "BucketAlreadyOwnedByYou":
            raise


if __name__ == "__main__":
    main()
