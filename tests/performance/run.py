"""Runs the load experiments against the AWS deployment and stores the raw results.

    python tests/performance/run.py prepare       a load generator in the same region, 500 events and 10 customers
    python tests/performance/run.py a             experiment A: search and booking at 10, 50 and 100 virtual users
    python tests/performance/run.py b             experiment B: event details without cache, with a cold and a warm cache
    python tests/performance/run.py clean         archives the events, deletes the customers and the generator

Deploy with RATE_LIMIT_PER_MINUTE=1000000 first: all load comes from one address and the gateway would refuse it.
Results go to tests/performance/results/*.json, one file per run.
"""
import json
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "scripts"))
STACK, STATE = "gise-server", HERE / ".state.json"
REGION, EVENTS, SECONDS = "eu-central-1", 500, 40


def aws(*args):
    r = subprocess.run(["aws", *args, "--region", REGION, "--output", "json"], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    if r.returncode:
        sys.exit(r.stderr.strip())
    return json.loads(r.stdout) if r.stdout.strip() else {}


def output(key):
    outputs = aws("cloudformation", "describe-stacks", "--stack-name", STACK)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outputs if o["OutputKey"] == key)


def remote(instance, command):
    """Runs a shell command on an instance through Session Manager and returns what it printed."""
    sent = aws("ssm", "send-command", "--instance-ids", instance, "--document-name", "AWS-RunShellScript",
               "--parameters", json.dumps({"commands": [command]}))["Command"]["CommandId"]
    while True:
        time.sleep(1.5)
        r = aws("ssm", "get-command-invocation", "--command-id", sent, "--instance-id", instance)
        if r["Status"] not in ("Pending", "InProgress", "Delayed"):
            break
    if r["Status"] != "Success":
        sys.exit(f"{command[:80]}: {r['Status']}\n{r['StandardErrorContent'][-1500:]}")
    return r["StandardOutputContent"]


def api():
    sys.argv[1:] = [f"https://{output('PublicIp').replace('.', '-')}.sslip.io"]
    import smoke_gateway
    return smoke_gateway


def prometheus(host, *queries):
    """Current values of some PromQL queries."""
    script = "; ".join(
        f"docker exec gise-prometheus-1 wget -qO- 'http://localhost:9090/api/v1/query?query={urlquote(q)}'; echo"
        for q in queries)
    values = []
    for line in remote(host, script).strip().splitlines():
        result = json.loads(line)["data"]["result"]
        values.append({",".join(v for k, v in sorted(r["metric"].items()) if k != "__name__"): float(r["value"][1])
                       for r in result})
    return values


def urlquote(text):
    from urllib.parse import quote
    return quote(text, safe="")


def prepare():
    smoke, host, bucket = api(), output("InstanceId"), output("ReleaseBucketName")
    me = aws("ec2", "describe-instances", "--instance-ids", host)["Reservations"][0]["Instances"][0]
    tags = "ResourceType=instance,Tags=[{Key=Name,Value=gise-load},{Key=project,Value=gise}]"
    setup = ("#!/bin/bash\nshutdown -P +180\nmkdir -p /work\ncurl -fsSL https://github.com/grafana/k6/releases/"
             "download/v0.56.0/k6-v0.56.0-linux-amd64.tar.gz | tar xz -C /usr/local/bin --strip-components 1\n"
             "snap install aws-cli --classic\ntouch /work/ready\n")
    generator = aws("ec2", "run-instances", "--image-id", me["ImageId"], "--instance-type", "t3.small",
                    "--subnet-id", me["SubnetId"], "--iam-instance-profile", f"Arn={me['IamInstanceProfile']['Arn']}",
                    "--instance-initiated-shutdown-behavior", "terminate", "--credit-specification",
                    "CpuCredits=standard", "--metadata-options", "HttpTokens=required",
                    "--tag-specifications", tags, "--user-data", setup)["Instances"][0]["InstanceId"]
    state = {"generator": generator, "host": host, "bucket": bucket, "run": uuid.uuid4().hex[:8]}
    STATE.write_text(json.dumps(state))
    print("generator", generator, flush=True)

    organizer = smoke.sign_in("load.organizer@example.com", "organizer")["AccessToken"]
    starts = datetime.now(UTC) + timedelta(days=330)
    stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")

    def create(n):
        kind, city = ("CONCERT", "THEATRE", "SPORT")[n % 3], ("Istanbul", "Ankara", "Izmir")[n % 3]
        path = "/api/v1/events"
        event = smoke.call("POST", path, organizer, {
            "name": f"Load Test Night {n}", "category": kind, "venue": f"Stage {n % 40}", "city": city,
            "description": "Generated for a load test. " * 12})[1]["id"]
        date = smoke.call("POST", f"{path}/{event}/occurrences", organizer, {
            "startsAt": stamp(starts + timedelta(days=n % 30)), "salesOpenAt": stamp(datetime.now(UTC) - timedelta(days=1)),
            "salesCloseAt": stamp(starts), "categories": [
                {"name": "Standing", "price": 20000 + n * 100, "capacity": 200_000},
                {"name": "Seat", "price": 50000 + n * 100, "capacity": 200_000}]})[1]
        if smoke.call("PATCH", f"{path}/{event}", organizer, {"status": "PUBLISHED"})[0] != 200:
            sys.exit("an event was not published")
        return event, date["categories"][0]["id"]

    with ThreadPoolExecutor(12) as pool:
        made = list(pool.map(create, range(EVENTS)))
    state["events"], state["categories"] = [e for e, _ in made], [c for _, c in made][:100]
    STATE.write_text(json.dumps(state))
    print(len(made), "events", flush=True)
    while not aws("ssm", "describe-instance-information", "--filters",
                  f"Key=InstanceIds,Values={generator}")["InstanceInformationList"]:
        time.sleep(3)
    remote(generator, "until [ -f /work/ready ]; do sleep 2; done; k6 version")
    print("generator ready")


def upload(state):
    """Fresh tokens and the current script, through the private release bucket."""
    smoke = api()
    with ThreadPoolExecutor(5) as pool:
        tokens = list(pool.map(lambda n: smoke.sign_in(f"load.{n}@example.com")["AccessToken"], range(10)))
    data = {"events": state["events"], "categories": state["categories"], "tokens": tokens, "run": uuid.uuid4().hex[:8]}
    files = {"data.json": json.dumps(data), "load.js": (HERE / "load.js").read_text()}
    for name, text in files.items():
        subprocess.run(["aws", "s3", "cp", "--quiet", "-", f"s3://{state['bucket']}/load/{name}", "--region", REGION],
                       input=text, text=True, check=True)
    remote(state["generator"], f"export PATH=$PATH:/snap/bin; aws s3 cp --recursive --quiet s3://{state['bucket']}/load /work")
    subprocess.run(["aws", "s3", "rm", "--quiet", f"s3://{state['bucket']}/load/data.json", "--region", REGION], check=True)


COUNTERS = ("sum(dynamodb_calls_total)", 'sum by (service) (http_request_duration_seconds_count{job="services"})')


def measure(state, name, scenario, vus, seconds=SECONDS, contended=False):
    host = state["host"]
    base = f"https://{output('PublicIp').replace('.', '-')}.sslip.io"
    before = prometheus(host, *COUNTERS)
    command = (f"cd /work && SCENARIO={scenario} VUS={vus} DURATION={seconds}s BASE={base} DATA=/work/data.json "
               f"{'CONTENDED=1 ' if contended else ''}k6 run --quiet load.js 2>&1 | grep -a SUMMARY")
    # Half way through, note which containers are busy.
    usage = f"sleep {seconds // 2}; docker stats --no-stream --format '{{{{.Name}}}} {{{{.CPUPerc}}}} {{{{.MemUsage}}}}'"
    started = datetime.now(UTC)
    with ThreadPoolExecutor(2) as pool:
        summary, stats = pool.submit(remote, state["generator"], command), pool.submit(remote, host, usage)
        summary, stats = summary.result(), stats.result()
    k6 = json.loads(summary.split("SUMMARY ", 1)[1])
    window = f"[{seconds}s]"
    time.sleep(6)  # one more scrape
    after = prometheus(host, *COUNTERS,
                       f'1 - avg(rate(node_cpu_seconds_total{{mode="idle"}}{window}))',
                       f'max_over_time(sum(rabbitmq_detailed_queue_messages_ready{{queue!~".*dead"}}){window[:-1]}:5s])',
                       'sum by (queue) (rabbitmq_detailed_queue_messages_ready{queue!~".*dead"}) > 0')
    count = lambda key: k6.get(key, {}).get("count", 0)
    duration = k6["http_req_duration"]
    result = {
        "name": name, "scenario": scenario, "virtualUsers": vus, "seconds": seconds, "startedAt": started.isoformat(),
        "requests": count("http_reqs"), "requestsPerSecond": round(k6["http_reqs"]["rate"], 1),
        "avgMs": round(duration["avg"], 1), "medianMs": round(duration["med"], 1), "p95Ms": round(duration["p(95)"], 1),
        "p99Ms": round(duration["p(99)"], 1), "maxMs": round(duration["max"], 1),
        "businessRejections": count("business_rejections"), "infrastructureErrors": count("infrastructure_errors"),
        "cacheHits": count("cache_hits"), "cacheMisses": count("cache_misses"), "cacheBypasses": count("cache_bypasses"),
        "dynamoDbCalls": round(after[0].get("", 0) - before[0].get("", 0)),
        "hostCpu": round(after[2].get("", 0), 3), "maxWaitingMessages": after[3].get("", 0), "waitingAfter": after[4],
        "containers": stats.strip().splitlines(), "k6": k6,
    }
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"{name:24} {result['requests']:>6} requests  {result['requestsPerSecond']:>7}/s  avg {result['avgMs']:>7}  "
          f"p95 {result['p95Ms']:>7}  409 {result['businessRejections']}  errors {result['infrastructureErrors']}  "
          f"hit/miss {result['cacheHits']}/{result['cacheMisses']}  dynamo {result['dynamoDbCalls']}  "
          f"cpu {result['hostCpu']:.0%}  queue {result['maxWaitingMessages']:.0f}", flush=True)


def drain(state):
    """Waits until the workers have caught up, so one run does not disturb the next."""
    while sum(prometheus(state["host"], 'sum(rabbitmq_detailed_queue_messages_ready{queue!~".*dead"})')[0].values()):
        time.sleep(3)


def experiment_a(state):
    measure(state, "warm-up", "search", 10, 15)
    for vus in (10, 50, 100):
        measure(state, f"a-search-{vus}", "search", vus)
    for vus in (10, 50, 100):
        measure(state, f"a-booking-{vus}", "booking", vus)
        drain(state)
    measure(state, "a-booking-50-one-category", "booking", 50, contended=True)
    drain(state)


def experiment_b(state):
    def cache(enabled):
        remote(state["host"], f"cd /opt/gise/current && sed -i 's/^CACHE_ENABLED=.*/CACHE_ENABLED={enabled}/' .env && "
                              "docker compose -f docker-compose.prod.yml up -d --wait catalog 2>&1 | tail -1")
        measure(state, "warm-up", "details", 10, 10)
    for round_ in (1, 2):
        cache("false")
        measure(state, f"b-disabled-{round_}", "details", 50)
        cache("true")
        remote(state["host"], "docker exec gise-redis-1 redis-cli flushall")
        measure(state, f"b-cold-{round_}", "details", 50)
        measure(state, f"b-warm-{round_}", "details", 50)


def clean(state):
    smoke = api()
    token = smoke.sign_in("load.organizer@example.com", "organizer")["AccessToken"]
    with ThreadPoolExecutor(12) as pool:
        answers = list(pool.map(lambda e: smoke.call("PATCH", f"/api/v1/events/{e}", token, {"status": "ARCHIVED"})[0],
                                state["events"]))
    print("archived", answers.count(200), "of", len(answers))
    aws("ec2", "terminate-instances", "--instance-ids", state["generator"])
    for name in ("organizer", *range(10)):
        smoke.cognito("admin-delete-user", "--user-pool-id", smoke.POOL, "--username", f"load.{name}@example.com",
                      ok_errors=["UserNotFoundException"])
    STATE.unlink()


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "prepare":
        prepare()
    elif step in ("a", "b"):
        state = json.loads(STATE.read_text())
        upload(state)
        (experiment_a if step == "a" else experiment_b)(state)
    elif step == "clean":
        clean(json.loads(STATE.read_text()))
    else:
        sys.exit(__doc__)
