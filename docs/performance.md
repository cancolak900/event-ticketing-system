# Performance tests

Measured on 30 December 2026 against the deployed system, through its public HTTPS address. Scripts and raw results are in [tests/performance](../tests/performance).

**In short**

- Search answers about 170 requests per second and booking about 40, on one host with two virtual CPUs. More users than that only wait longer: experiment A had no failed requests up to 100 virtual users. In the later runs with faster search, [1 of 27,312 requests failed](#what-the-tests-changed).
- The Redis cache raises event details from 299 to 533 requests per second, cuts the average time from 166 to 93 ms, and saves DynamoDB every read once it is warm.
- 50 users competing for 500 tickets bought exactly 500.
- The tests led to a change that made search 31% faster.

## Setup

| | |
|---|---|
| Host | One EC2 `c7i-flex.large` in Frankfurt: 2 vCPU, 4 GB. It runs every container: gateway, three services, their workers, PostgreSQL, Redis, RabbitMQ, Meilisearch and monitoring. Outside of these tests the system runs on a smaller `t3.small`. |
| Load | k6 0.56 on its own `t3.small` in the same region, so that the internet connection of a laptop does not hide small differences |
| Users | 10, 50 and 100 virtual users without pauses between requests, 40 seconds each, after a warm-up |
| Data | 500 published events with 1,000 ticket categories added to the sample events, 200,000 tickets in each category, 10 customer accounts |
| Changed for the test | The gateway normally allows 300 requests per minute from one address. That limit was raised, because all load comes from one machine. |

A `409` because no tickets are left is a correct answer and is counted as a business rejection. Errors are 5xx and 429 answers, timeouts and lost connections.

## Experiment A: more and more users

*Search* mixes ten search words, categories and ticket counts. *Booking* creates a booking for one ticket; each user has a ticket category of their own.

![Response time under load](charts/load-latency.svg)
![Throughput under load](charts/load-throughput.svg)

| Run | Users | Requests | Avg ms | p95 ms | p99 ms | Requests/s | Rejected (409) | Errors | Host CPU | Longest queue |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `a-search-10` | 10 | 7,177 | 55.5 | 128.5 | 151.7 | 178.9 | 0 | 0 (0.00%) | 86% | 0 |
| `a-search-50` | 50 | 6,936 | 288.2 | 479.5 | 595.9 | 172.4 | 0 | 0 (0.00%) | 81% | 0 |
| `a-search-100` | 100 | 6,809 | 586.4 | 846.2 | 992.4 | 168.8 | 0 | 0 (0.00%) | 74% | 0 |
| `a-booking-10` | 10 | 1,748 | 228.8 | 341.1 | 391.7 | 43.6 | 0 | 0 (0.00%) | 98% | 1,730 |
| `a-booking-50` | 50 | 1,547 | 1305.4 | 1740.9 | 2148.8 | 38.0 | 0 | 0 (0.00%) | 96% | 1,315 |
| `a-booking-100` | 100 | 1,615 | 2532.4 | 3065.2 | 3689.6 | 38.6 | 0 | 0 (0.00%) | 98% | 1,347 |

**Both are at their limit with 10 users already.** Throughput stays flat, so ten times the users means ten times the waiting. Nothing breaks: requests queue and are all answered.

**What limits search:** Meilisearch. Asked directly on the same host it handles about 330 searches per second with 32 parallel requests, no more than the 325 with 8. The catalog sent it two searches for most requests, and 330 / 1.9 is close to the 172 requests per second measured.

**What limits booking:** the two CPUs of the host, which were 96 to 98% busy. A booking locks its stock row and writes the booking and its message in one transaction. The work goes on after the answer: every message is published, then consumed by the notification, attendance and search index workers on the same two CPUs. Up to 1,730 messages waited during the runs, and all of them were processed afterwards. In production the workers would run on other machines than the API.

## Many users, few tickets

| Run | Users | Requests | Avg ms | p95 ms | p99 ms | Requests/s | Rejected (409) | Errors | Host CPU | Longest queue |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `stock-one-category` | 50 | 1,566 | 1284.9 | 2155.5 | 2874.9 | 38.5 | 0 | 0 (0.00%) | 95% | 1,190 |
| `stock-500-tickets` | 50 | 3,118 | 642.3 | 1351.0 | 1872.1 | 77.4 | 2,618 | 0 (0.00%) | 73% | 342 |

- Everybody buying from the same category is as fast as everybody buying from a different one. The row lock is short, and the CPU is the limit first.
- With 500 tickets on sale, 500 bookings were created, PostgreSQL holds 500 sold tickets, and none are left. The other 2,618 requests were told that not enough tickets are left.

## Experiment B: with and without Redis

Event details for random events out of 500, at 50 virtual users. The three configurations ran one after the other, twice. *Cold* starts with an empty Redis. `X-Cache` in the answers says whether the cache was used, and the catalog counts its calls to DynamoDB.

![Response time with and without the cache](charts/cache-latency.svg)
![DynamoDB calls with and without the cache](charts/cache-database.svg)

| Run | Users | Requests | Avg ms | p95 ms | p99 ms | Requests/s | Rejected (409) | Errors | Host CPU | Hit / miss | DynamoDB calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `b-disabled-1` | 50 | 11,996 | 166.1 | 241.1 | 289.1 | 299.4 | 0 | 0 (0.00%) | 65% | 0 / 0 | 11,996 |
| `b-cold-1` | 50 | 21,332 | 93.3 | 162.5 | 189.3 | 532.8 | 0 | 0 (0.00%) | 74% | 20,825 / 507 | 507 |
| `b-warm-1` | 50 | 21,263 | 93.6 | 164.4 | 211.8 | 531.1 | 0 | 0 (0.00%) | 68% | 21,263 / 0 | 0 |
| `b-disabled-2` | 50 | 11,993 | 166.3 | 240.9 | 279.3 | 299.2 | 0 | 0 (0.00%) | 69% | 0 / 0 | 11,993 |
| `b-cold-2` | 50 | 19,543 | 101.9 | 160.4 | 254.9 | 487.9 | 0 | 0 (0.00%) | 76% | 19,029 / 514 | 514 |
| `b-warm-2` | 50 | 21,395 | 93.1 | 157.4 | 187.0 | 534.3 | 0 | 0 (0.00%) | 73% | 21,395 / 0 | 0 |

- **Gain:** 78% more requests per second and 44% less waiting. In a warm cache no request reached DynamoDB. Without it, every request did, and on-demand tables charge for each read.
- **Cold cache:** each of the 500 events is read from DynamoDB about once, which is over after the first second or so. That is why the cold run is almost as good as the warm one. In the first cold run, misses took 137 ms on average and hits 92 ms.
- **What remains:** also from the cache an answer took 93 ms at 50 users, but only 18 ms with 10 users in the warm-up. The time is spent waiting for the single Python process of the catalog, which used 93% of a CPU core.
- **Price of the cache:** one more system to run, and a copy that can be out of date. A change replaces the cached event at once. If Redis cannot be reached in that moment, the old copy lives for up to five minutes. Prices and stock are therefore never taken from this cache.

## What the tests changed

The first idea about search was that the single Python process was the limit, so a second copy of the catalog service should help. It did not (`scale-…` below): both copies were half idle, waiting for Meilisearch.

The second search of each request existed to show the next date of an event instead of any matching one. That rule is now part of the ranking inside Meilisearch, so one search is enough (`tuned-…` below).

| Run | Users | Requests | Avg ms | p95 ms | p99 ms | Requests/s | Rejected (409) | Errors | Host CPU | Longest queue |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `scale-search-50-copies-1` | 50 | 6,736 | 296.4 | 485.7 | 600.3 | 167.6 | 0 | 0 (0.00%) | 74% | 0 |
| `scale-search-50-copies-2` | 50 | 6,704 | 297.8 | 538.3 | 668.8 | 166.8 | 0 | 0 (0.00%) | 82% | 0 |
| `tuned-search-10` | 10 | 9,144 | 43.6 | 82.8 | 102.5 | 228.5 | 0 | 0 (0.00%) | 85% | 0 |
| `tuned-search-50` | 50 | 9,072 | 220.0 | 343.1 | 433.5 | 226.1 | 0 | 1 (0.01%) | 78% | 0 |
| `tuned-search-100` | 100 | 9,096 | 438.4 | 630.7 | 736.6 | 226.0 | 0 | 0 (0.00%) | 76% | 0 |

Search went from 172 to 226 requests per second at 50 users, and its 95th percentile from 480 to 343 ms.

One of the 27,312 requests in the last runs got a `503`. The catalog had not logged the reason. The answer came after 200 ms, long before any timeout, which points to a dropped connection to Meilisearch. The catalog now repeats a search once in that case and logs the kind of failure.

## Limits of these tests

- One host and one short run per level. Expect a few percent of difference between runs.
- Virtual users do not pause. 100 of them create far more load than 100 people.
- The dataset is small. Search was not tested with tens of thousands of events.

## During the tests

![Grafana during the load tests](screenshots/grafana-load-test.png)

The dashboard shows the search runs, the bookings with their message queues, and the two rounds of the cache experiment: `BYPASS` with DynamoDB calls, then `HIT` without them.

## Run it again

Deploy with `RATE_LIMIT_PER_MINUTE=1000000 scripts/deploy.sh app`, then run `python3 tests/performance/run.py` with `prepare`, `a`, `b`, `stock`, `scale` or `tuned`, and `clean`. `python3 tests/performance/report.py` rebuilds the charts and tables. Deploy again without the setting afterwards.
