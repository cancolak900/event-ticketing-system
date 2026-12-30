# Monthly costs

Calculated on 30 December 2026 for Frankfurt (`eu-central-1`), in US dollars, without tax. A month has 730 hours. Prices are on-demand prices from the [AWS Price List API](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/price-changes.html). Free allowances are from the AWS pricing pages listed [below](#sources).

| | Price list | After free allowances |
|---|---:|---:|
| [Running deployment](#running-deployment) | **$24** | **$23**, paid with credits |
| [Production](#production), 20,000 active customers | **$1,221** | **$1,042** |
| [Production, optimized](#making-it-cheaper) | | **about $547** |

## Running deployment

One `t3.small` runs all containers. PostgreSQL, Redis, RabbitMQ, Meilisearch, the gateway, the services and the monitoring share this one machine, so it is counted once and they have no price of their own.

Assumed use: a few test users, up to 100,000 reads and 100,000 writes in DynamoDB, 1 GB of logs, 1 GB of traffic from CloudFront and 1 GB from the host.

| Component | Configuration | Calculation | Price list | Free allowance | Left |
|---|---|---|---:|---:|---:|
| Host for 15 containers | EC2 `t3.small`, 2 vCPU, 2 GB | 730 h × 0.024 | 17.52 | | 17.52 |
| Disk | 20 GB gp3 | 20 × 0.0952 | 1.90 | | 1.90 |
| Public address | 1 IPv4 | 730 h × 0.005 | 3.65 | | 3.65 |
| DynamoDB | 2 tables, on demand | 0.1M × 0.1525 + 0.1M × 0.7625 | 0.09 | | 0.09 |
| S3 | Under 0.1 GB, uploads and reads | | 0.02 | | 0.02 |
| CloudFront | 1 GB, 100,000 requests | 0.085 + 10 × 0.012 | 0.21 | −0.21 | 0.00 |
| Cognito | 10 active users, Essentials | 10 × 0.015 | 0.15 | −0.15 | 0.00 |
| Lambda and Scheduler | 730 runs | | 0.00 | | 0.00 |
| CloudWatch Logs | 1 GB, kept 7 days | 0.63 + 0.01 | 0.64 | −0.64 | 0.00 |
| Traffic from the host | 1 GB | 0.09 | 0.09 | −0.09 | 0.00 |
| Certificates | ACM, Let's Encrypt | | 0.00 | | 0.00 |
| **Total** | | | **24.27** | **−1.09** | **23.18** |

The $23.18 are covered by the credits of a new AWS account, so nothing is paid in the end. This is a discount and not part of the price: once the credits are used up, the system costs $23 a month. The domain was already there. The larger machine and the load generator of the [performance tests](performance.md) ran for a few hours and are not in the monthly price.

## Production

### Workload

| Given | | Added assumption | |
|---|---:|---|---:|
| Registered / active customers | 100,000 / 20,000 | API requests in total | 4M |
| Events | 5,000 | Database storage | 20 GB, all priced in RDS |
| Searches | 1M | DynamoDB reads / writes | 5M / 3M |
| Event details | 2M | CloudFront / API traffic | 80 / 20 GB |
| Booking requests | 50,000 | CloudFront requests | 10M |
| Events and messages | 500,000 | Lambda: 0.5 s with 256 MB | 62,500 GB-s |
| Function invocations | 500,000 | Logs | 20 GB |
| Images / databases | 50 / 20 GB | Metrics and alarms | 20 / 20 |
| Outbound traffic | 100 GB | Traffic between zones | 50 GB |

One million searches a month are 0.4 a second on average. The machines below are not chosen for that average but for two needs: a copy of everything in a second data centre, and room for the first minutes of a popular sale.

### Architecture

```mermaid
flowchart TB
    users(["Customers"]) --> cf["CloudFront"] --> s3[("S3")]
    users --> cog["Cognito"]
    users --> waf["WAF, load balancer"]
    subgraph vpc["VPC in two availability zones"]
        subgraph private["Private subnets: containers on Fargate"]
            kong["Kong × 2"]
            apis["Catalog × 2, Booking × 2<br/>Notification × 2"]
            workers["Workers × 6"]
        end
        subgraph data["Private subnets: data"]
            rds[("RDS PostgreSQL<br/>primary and standby")]
            cache[("ElastiCache × 2")]
            meili[("Meilisearch × 2")]
            mq{{"Amazon MQ, RabbitMQ × 3"}}
        end
    end
    waf --> kong --> apis
    apis --> rds & cache & meili & ddb[("DynamoDB")]
    apis --> s3
    workers <-.-> mq
    workers --> rds & cache & meili & ddb
    sch["Scheduler"] -.-> fn["Lambda"] --> ddb
```

### Price

| Component | Configuration | Calculation | Price list | Free allowance | Left |
|---|---|---|---:|---:|---:|
| Load balancer | 1 ALB, 1 capacity unit | 730 × (0.027 + 0.008) | 25.55 | | 25.55 |
| Gateway | Kong, 2 Fargate tasks with 0.5 vCPU, 1 GB | 2 × 730 × (0.5 × 0.03725 + 0.00409) | 33.16 | | 33.16 |
| API services | 4 tasks with 0.5 vCPU, 1 GB; 2 with 0.25 vCPU, 0.5 GB | same prices | 82.91 | | 82.91 |
| Workers | 6 tasks with 0.25 vCPU, 0.5 GB | same prices | 49.75 | | 49.75 |
| Relational database | RDS PostgreSQL `db.t4g.medium` Multi-AZ, 20 GB | 730 × 0.149 + 20 × 0.274 | 114.25 | | 114.25 |
| NoSQL database | DynamoDB on demand, under 25 GB | 5 × 0.1525 + 3 × 0.7625 | 3.05 | | 3.05 |
| Cache | ElastiCache Valkey, 2 × `cache.t4g.small` | 2 × 730 × 0.0288 | 42.05 | | 42.05 |
| Messaging | Amazon MQ for RabbitMQ, 3 × `mq.m7g.medium`, 5 GB | 730 × 0.4914 + 5 × 0.119 | 359.32 | | 359.32 |
| Search | Meilisearch on 2 × `t4g.medium` with 20 GB | 2 × (730 × 0.0384 + 20 × 0.0952) | 59.87 | | 59.87 |
| Functions and schedule | 500,000 invocations | 0.10 + 0.83 + 0.58 | 1.51 | −1.51 | 0.00 |
| Storage | S3, 50 GB, 1M reads | 50 × 0.0245 + 100 × 0.0043 | 1.66 | | 1.66 |
| Web and image delivery | CloudFront, 80 GB, 10M requests | 80 × 0.085 + 1,000 × 0.012 | 18.80 | −18.80 | 0.00 |
| Authentication | Cognito Essentials, 20,000 active users | 20,000 × 0.015 | 300.00 | −150.00 | 150.00 |
| Monitoring and logs | 20 GB, 20 metrics, 20 alarms | 12.60 + 0.65 + 6.00 + 2.00 | 21.25 | −7.15 | 14.10 |
| Firewall | WAF, 3 rules, 4M requests | 5 + 3 + 2.40 | 10.40 | | 10.40 |
| Secrets and images | 5 secrets, 5 GB in ECR | 2.00 + 0.50 | 2.50 | | 2.50 |
| Private network | 2 NAT gateways, 30 GB; 4 IPv4; 50 GB between zones | 75.92 + 1.56 + 14.60 + 1.00 | 93.08 | | 93.08 |
| Outbound traffic of the API | 20 GB | 20 × 0.09 | 1.80 | −1.80 | 0.00 |
| **Total** | | | **1,220.91** | **−179.26** | **1,041.65** |

The 20 GB of database storage are priced in RDS, the more expensive place. DynamoDB storage adds nothing, because its first 25 GB each month are free.

Not included: sending real e-mail or SMS, payment fees, support plans and a test environment.

### What the difference buys

| | Running deployment | Production |
|---|---|---|
| **Availability** | One machine. If it stops, the API stops. Data survives a restart, but the disk has no automatic backup. | Every part exists twice in two data centres. RDS switches to its standby by itself and can be restored to any minute of the last days. |
| **Scalability** | Fixed: about 170 to 226 searches or 40 bookings a second in the [tests](performance.md), on a larger machine than the usual one | API containers are added when CPU use rises. Workers no longer take CPU time from the API. |
| **Deployment** | A few seconds of interruption for each service | New containers start before the old ones stop |
| **Security** | Databases closed inside the Docker network, passwords on the host | Private subnets, Secrets Manager, a firewall, one IAM role for each service |
| **Cost** | $23, almost all of it for one machine | 45 times as much, about 5 cents for each active customer |

Three changes to the software are part of this plan: the rate limits of Kong move into Redis so that both copies count together, each Meilisearch node gets a queue of its own because the free edition does not replicate, and database passwords come from Secrets Manager.

### Making it cheaper

The largest items are not the services but the broker, the sign-in and the network.

| Change | Saves about | Price of the change |
|---|---:|---|
| SNS and SQS instead of RabbitMQ: 500,000 messages are about 2 million requests at $0.40 per million | $358 | The messaging module must be rewritten, and local development needs an emulator |
| Cognito Lite instead of Essentials, $0.0055 for each user. Sign-up, sign-in and groups are enough here. | $95 | No customized sign-in pages from AWS |
| One NAT gateway instead of two, with its address | $42 | If its zone fails, containers cannot reach the internet |
| **After these three** | **about $495 less: $547 a month** | |

Smaller steps: Amazon API Gateway at $1.20 per million requests instead of two Kong containers, savings plans and reserved nodes once the load is known, Fargate Spot for workers, which can be stopped at any time without losing messages, and shorter log retention. The [cache](performance.md#experiment-b-with-and-without-redis) already removes most DynamoDB reads. At this size it is worth more for its speed than for the money: 2 million reads cost 30 cents.

## Sources

AWS Price List API, services AmazonEC2, AmazonECS, AmazonRDS, AmazonElastiCache, AmazonMQ, AmazonDynamoDB, AWSLambda, AWSEvents, AmazonS3, AmazonCloudFront, AmazonCognito, AmazonCloudWatch, awswaf, AWSELB and AWSSecretsManager, read on 30 December 2026.

Free allowances for each month, read on the same day: [Cognito](https://aws.amazon.com/cognito/pricing/) 10,000 active users, [CloudFront](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/) 1 TB and 10 million requests, [Lambda](https://aws.amazon.com/lambda/pricing/) 1 million requests and 400,000 GB-seconds, [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/) 5 GB of logs, 10 metrics and 10 alarms, [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) 25 GB of storage, [EC2](https://aws.amazon.com/ec2/pricing/on-demand/) 100 GB of outbound traffic. EventBridge Scheduler has 14 million free invocations in the price list.
