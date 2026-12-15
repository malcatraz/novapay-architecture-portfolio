# What NovaPay costs as it runs now

For Dana Brooks (CTO), from the Architecture & Leadership cost analyst. Read only, us-east-1, written 2026-12-15.
List prices: AWS Price List (`aws pricing get-products`, on-demand, "US East (N. Virginia)"), before any free allowance and without tax.
**Data window: 2026-12-11 00:00 to 2026-12-15 00:00 UTC, 4 full days** (the stack was created 2026-12-10 00:44 UTC, so Dec 10 is not a full day).
A month is 730 hours, so 4-day usage x **7.6042** (730 / 24 / 4) = usage per month. Money is computed in exact decimals and rounded to cents only for display.

**Bottom line: NovaPay costs $2.31 a month at list price, 4.6% of the $50 budget.** With the novapay tool's own pieces the account costs $2.71.

| # | Piece | Unit price | Usage per month | Monthly total ($) | Price source (service, SKU / usagetype) | Usage source |
|---|---|---|---|---:|---|---|
| 1 | CloudWatch: 8 alarms | $0.10 per alarm-month | 8 alarms | 0.80 | AmazonCloudWatch, EVETVUGEN3MUTMXM / CW:AlarmMonitorUsage | `cloudwatch describe-alarms` (8, standard resolution, 300 s) |
| 2 | Legacy server disk, 8 GB gp3 | $0.08 per GB-month | 8 GB-months (billed even when the server is off) | 0.64 | AmazonEC2, JG3KUJMBRGHV3N8G / EBS:VolumeUsage.gp3 | `ec2 describe-volumes` (8 GB, 3,000 IOPS / 125 MB/s = included baseline) |
| 3 | CloudWatch: 1 custom metric `DiskUsedPercent` | $0.30 per metric-month | 1 metric | 0.30 | AmazonCloudWatch, KG586CTNGQ4VRZKZ / CW:MetricMonitorUsage (first 10,000) | `cloudwatch list-metrics --namespace NovaPay/Legacy` |
| 4 | CloudWatch API requests (status checker reads 3 metrics every 5 min; legacy server sends its disk metric). **Not priced in costs.md** | $0.01 per 1,000 requests | 26,432 requests (3 x 1,152 runs + 20 sends, x 7.6042) | 0.26 | AmazonCloudWatch, UTXVGKBT732UDP5N / CW:Requests | AWS/Usage CallCount GetMetricStatistics (864/day) and PutMetricData (5/day); status code: 3 `get_metric_statistics` per run |
| 5 | Legacy server t4g.micro | $0.0084 per hour | 13.14 hours (0.4319 h/day x 30.42 days) | 0.11 | AmazonEC2, 6U8TKDT6A9WNJNP5 / BoxUsage:t4g.micro | CloudTrail StartInstances/StopInstances: 5 pairs, each 23:55:42 to 00:21:37 UTC (1,554-1,555 s) |
| 6 | Legacy server public IPv4 | $0.005 per hour | 13.14 hours (only while running) | 0.07 | AmazonVPC, 4GQUNXTFWVSGPUZK / USE1-PublicIPv4:InUseAddress | same CloudTrail pairs; `ec2 describe-addresses` (no Elastic IP) |
| 7 | Lambda `novapay-status` (every 5 min), 256 MB arm64 | $0.0000133334 per GB-s; $0.20 per million requests | 8,760 runs; 4,779.8 GB-s (2.18 s each) | 0.07 | AWSLambda, 72SBSFWPMDTH8S3J / Lambda-GB-Second-ARM (tier 1); K7BX6567RJ67A2KE / Request-ARM | AWS/Lambda Invocations 1,152 and Duration 2,514,299 ms |
| 8 | Lambda `novapay-api` (payments code), 256 MB arm64 | same as row 7 | 2,684 calls; 2,045.1 GB-s (3.05 s each) | 0.03 | AWSLambda, same SKUs as row 7 | AWS/Lambda Invocations 353 and Duration 1,075,770 ms |
| 9 | S3 `novapay-receipts-*` | $0.005 per 1,000 PUT; $0.0004 per 1,000 other requests; $0.023 per GB-month | 2,190 receipt writes; 8,760 policy checks; 0.0007 GB | 0.01 | AmazonS3, E9YHNFENF4XQBZR6 / Requests-Tier1; ZWQ6Q48CRJXX4FXE / Requests-Tier2; WP9ANXZGBYYSGJEA / TimedStorage-ByteHrs | `s3api list-objects-v2` (563 objects, 700,917 B; 72 new per day by LastModified); AWS/Usage GetBucketPolicyStatus 288/day |
| 10 | KMS requests, AWS-managed Lambda key (decrypts the functions' settings on cold start). **Not in the diagram** | $0.03 per 10,000 requests | 3,103 requests | 0.01 | awskms, MFEBZPX8NHM5FY7Z / us-east-1-KMS-Requests | AWS/KMS SuccessfulRequest Decrypt 408; `lambda list-functions` KMSKeyArn empty = AWS-managed key, no key fee |
| 11 | DynamoDB `novapay-payments` (+ index `by_merchant`), on-demand | $0.625 per million writes; $0.125 per million reads; storage $0.00 for first 25 GB | 4,380 writes; 7,262 reads; 0.0005 GB | 0.00 | AmazonDynamoDB, FGXVD96DKJMUASY3 / WriteRequestUnits; 4W4ZMC46EHE8XTTZ / ReadRequestUnits; F3E2EDSYC6ZNW7XP / TimedStorage-ByteHrs | AWS/DynamoDB Consumed Write/Read CapacityUnits (table + index); `describe-table` TableSizeBytes 228,140 |
| 12 | CloudWatch Logs, 2 NovaPay log groups. **Not in the diagram** | $0.50 per GB ingested; $0.03 per GB-month stored | 0.0060 GB in; 0.0007 GB kept | 0.00 | AmazonCloudWatch, S8QGXX5R2BKKMDSJ / USE1-DataProcessing-Bytes; 6K9ADYQAHV5KX9KZ / USE1-TimedStorage-ByteHrs | AWS/Logs IncomingBytes 853,245 B; `logs describe-log-groups` storedBytes 699,452 |
| 13 | DynamoDB `novapay-ledger` (+ index) | same as row 11 | 4,502 writes; 0 reads | 0.00 | AmazonDynamoDB, same SKUs as row 11 | same metrics; TableSizeBytes 49,494 |
| 14 | EventBridge bus `novapay` | $1.00 per million custom events | 2,251 events | 0.00 | AWSEvents, ZA92ERYNKX457AJD / USE1-Event-64K-Chunks | AWS/Events PutEventsEntriesCount 296 |
| 15 | CloudFront `E3PU35NGUY53VJ` | $0.01 per 10,000 HTTPS requests; $0.085 per GB (US) | 525 requests; 0.0087 GB | 0.00 | AmazonCloudFront, NPFD6SEH9MXS8M4J / US-Requests-Tier2-HTTPS; GV2WFGX37Q9PDSHF / US-DataTransfer-Out-Bytes | AWS/CloudFront Requests 69, BytesDownloaded 1,235,390 |
| 16 | DynamoDB `novapay-payouts` (+ index) | same as row 11 | 122 writes; 4,441 reads | 0.00 | AmazonDynamoDB, same SKUs as row 11 | same metrics; TableSizeBytes 4,314 |
| 17 | API Gateway HTTP API `novapay-api` | $1.00 per million requests | 494 requests | 0.00 | AmazonApiGateway, FC2TWT2UEPTBKVBX / USE1-ApiGatewayHttpRequest | AWS/ApiGateway Count 65 |
| 18 | S3 `novapay-web-*` | $0.0004 per 1,000 GET; $0.023 per GB-month | at most 525 GETs; 0.0001 GB | 0.00 | AmazonS3, ZWQ6Q48CRJXX4FXE / Requests-Tier2; WP9ANXZGBYYSGJEA / TimedStorage-ByteHrs | `list-objects-v2` (14 objects, 107,448 B); GETs capped at CloudFront requests |
| 19 | S3 `novapay-backups-*` | $0.023 per GB-month | 0 GB (empty) | 0.00 | AmazonS3, WP9ANXZGBYYSGJEA / TimedStorage-ByteHrs | `list-objects-v2` (0 objects) |
| 20 | DynamoDB `novapay-refunds` (+ index) | same as row 11 | 0 writes; 0 reads | 0.00 | AmazonDynamoDB, same SKUs as row 11 | same metrics; TableSizeBytes 564 |
| 21 | CloudFront function `novapay-rewrite`. **Not in the diagram** | $0.00 for the first 2 million runs | 46 runs | 0.00 | AmazonCloudFront, QAZUUEJG8GARJCET / Executions-CloudFrontFunctions | AWS/CloudFront FunctionInvocations 6 |
| 22 | EventBridge Scheduler, 3 schedules (status checks, practice buyers, legacy wake-up) | $0.00 for the first 14 million runs | 10,980 runs | 0.00 | AWSEvents, UYXR5PNB8BYSVPGV / USE1-ScheduledInvocation | AWS/Scheduler InvocationAttemptCount 1,444 (361/day) |
| 23 | SSM parameters `/novapay/legacy/heartbeat`, `/novapay/module` (Standard). **Not in the diagram** | $0.00 (Price List only lists Advanced / higher-throughput) | 8,760 reads; 152 writes | 0.00 | AWSSystemsManager, no Standard SKU (only USE1-PS-Advanced-Param-Tier1, USE1-PS-Param-Processed-Tier1/2) | `ssm describe-parameters`; AWS/Usage GetParameter 288/day, PutParameter 5/day |
| 24 | Firewall `novapay-legacy-sg`, VPC, 2 subnets, internet gateway | $0.00 (no SKU) | 1 each | 0.00 | AmazonEC2 / AmazonVPC: no Price List product for these | `resourcegroupstaggingapi get-resources` |
| | **NovaPay total** | | | **2.31** | **4.6% of the $50.00 budget** | |

The rows shown add up to $2.30; the total is $2.31 because each row is rounded to the cent but the total is computed from the exact amounts (the rows shown as $0.00 still cost fractions of a cent).

**The novapay tool's own pieces (not in the NovaPay total)**

| Piece | Unit price | Usage per month | Monthly total ($) | Price source | Usage source |
|---|---|---|---:|---|---|
| Secret `novapay-agent-key` (name only) | $0.40 per secret-month | 1 secret; 0 reads | 0.40 | AWSSecretsManager, BJ3PQ9BYGU6P632F / USE1-AWSSecretsManager-Secrets | `secretsmanager list-secrets` (name only); AWS/Usage GetSecretValue 0 |
| Lambda `novapay-platform`, 512 MB arm64, + its logs | as row 7; logs as row 12 | 23 runs; 20.3 GB-s | 0.00 | AWSLambda, 72SBSFWPMDTH8S3J; K7BX6567RJ67A2KE | AWS/Lambda Invocations 3 (all on Dec 13), Duration 5,328 ms |
| **Account total (NovaPay + tool)** | | | **2.71** | 5.4% of the $50.00 budget | |

**What drives the cost:** things that are always on, not customers: the 8 alarms, the disk metric and the status checker's metric reads ($1.36), plus the old server's disk ($0.64), make up 89% of the bill and stay the same with zero or 10x customers.

**Free allowance:** AWS's always-free allowances (Lambda 1M requests and 400,000 GB-s; CloudWatch 10 alarms, 10 metrics, 1M API requests and 5 GB of logs; KMS 20,000 requests; CloudFront 10M requests and 1 TB) cover rows 1, 3, 4, 7, 8, 10, 12 and 15, so about **$1.47 comes off and the real bill is about $0.84/month for NovaPay** (mostly the disk). `novapay status` today: $0.20 spent this month.

**Why this differs from costs.md** ($2.12 product, $2.52 account on 2026-12-13): with 4 full days of data we now price the status checker's 26,000 CloudWatch metric reads a month (+$0.26) and KMS (+$0.01), which costs.md missed. The measured server time is 0.43 h/day, not the assumed 0.5 h (-$0.03), and S3 now uses measured requests instead of a Cost Explorer pace (-$0.06). Net +$0.19.

**Assumptions**
- Usage = CloudWatch daily sums for Dec 11-14 UTC x 7.6042. Dec 10 (setup day, 272 receipts) is left out. Our own analysis calls (67 extra metric reads on Dec 12-13) are not counted as NovaPay.
- Legacy server: 5 CloudTrail start/stop pairs, average 1,554.8 s = 0.4319 h/day. The first-launch run on Dec 10 is excluded. Per-second billing. Unlimited CPU credits are on, but no surplus credits were charged (CPUSurplusCreditsCharged = 0).
- Custom metric at the full $0.30. AWS bills custom metrics by the hour they receive data, and this one gets data only 00:00-00:20 UTC, so the real charge may be nearer $0.01. $0.30 is the upper bound.
- S3 has no request metrics. Writes = new receipt objects (72/day). Reads = the status checker's bucket-policy check (1/run), plus at most one GET per CloudFront request for the web bucket. Public receipt downloads are not counted (not measurable read-only).
- Storage is today's size held for a full month: receipts grow ~110 KB/day, so still under $0.01. DynamoDB storage (tables + indexes, 0.0005 GB) is inside the $0.00 first-25-GB tier.
- Lambda uses measured total duration (billing rounds each call up to 1 ms, which changes nothing at this size). Every KMS request (408) is counted as NovaPay, including the few from `novapay-platform`.
- Not priced (well under $0.01): internet data out from the legacy server (2 API calls a day) and CloudFront-to-origin bytes (BytesUploaded = 0).
- 10x traffic: the traffic-driven rows (8, 9 writes, 11, 13, 14, 15, 17, logs) total about $0.05 today, so 10x adds about $0.45. Everything else stays flat.
- A second KMS key (771a0689...) had no requests in the window. Our agent cannot describe it (AccessDenied) or tie it to NovaPay, so it is not priced. If it were customer-managed it would add $1.00/month (us-east-1-KMS-Keys, U553K98XGDXCYHWS). Ask the platform owner.
- No Cost Explorer calls were made. All unit prices come from `aws pricing get-products` on 2026-12-15.
