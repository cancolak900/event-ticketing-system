"""What the catalog counts besides requests: how the cache does and how often DynamoDB is called."""
from prometheus_client import Counter

CACHE_READS = Counter("event_cache_reads_total", "Event detail lookups by result", ["result"])
DYNAMODB_CALLS = Counter("dynamodb_calls_total", "Calls to DynamoDB by operation", ["operation"])
