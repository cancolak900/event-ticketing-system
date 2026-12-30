"""Creates the table in DynamoDB Local. The deployed table comes from CloudFormation."""
from botocore.exceptions import ClientError

from app import store
from app.config import get_settings


def main() -> None:
    s = get_settings()
    if not s.dynamodb_endpoint:
        raise SystemExit("refusing to run without a local endpoint")
    keys = lambda h, r: [{"AttributeName": h, "KeyType": "HASH"}, {"AttributeName": r, "KeyType": "RANGE"}]
    try:
        store._table().meta.client.create_table(
            TableName=s.notification_table, BillingMode="PAY_PER_REQUEST", KeySchema=keys("pk", "sk"),
            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n in ("pk", "sk", "gsi1pk", "gsi1sk")],
            GlobalSecondaryIndexes=[{"IndexName": store.REMINDER_INDEX, "KeySchema": keys("gsi1pk", "gsi1sk"),
                                     "Projection": {"ProjectionType": "ALL"}}])
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceInUseException":
            raise


if __name__ == "__main__":
    main()
