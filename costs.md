# What NovaPay costs, today and at 10x traffic

For Dana Brooks (CTO), from the Architecture & Leadership cost analyst. Read only, us-east-1, 2026-12-13.
Diagram: `architecture/novapay.png`. A month here means 730 hours (30.42 days), the AWS billing convention.

**Bottom line:** at list price NovaPay costs **$2.12/month today** and **$2.67/month at 10x traffic**. That is 4% and 5%
of the $50 budget. What AWS really billed for Dec 1-12 was **$0.12** (Cost Explorer; `novapay status` also says
$0.12), because the always-free allowance covers Lambda and CloudWatch at this size. **What drives the cost:** pieces that
are always there (8 alarms and the old server's disk), not customers. 10x more traffic adds only about 55 cents.

## Price table (list price, before any free allowance; sorted by today)

| # | Piece | Today $/mo | 10x $/mo | What drives the cost | Unit price (AWS Price List) | Usage today (source) |
|---|---|---:|---:|---|---|---|
| 1 | Monitoring: 8 alarms, 1 custom metric, Lambda logs | 1.10 | 1.11 | Number of alarms (fixed) | $0.10/alarm-month; $0.30/metric-month; $0.50/GB logs in; $0.03/GB-month logs kept | 8 alarms x 0.10 = 0.80; 1 metric (`DiskUsedPercent`) x 0.30 = 0.30; 0.006 GB logs/mo = 0.003 (describe-alarms, list-metrics, AWS/Logs IncomingBytes) |
| 2 | Legacy server disk, 8 GB gp3 | 0.64 | 0.64 | Paid every hour, even when the server is off | $0.08/GB-month | 8 GB x 0.08 (describe-volumes) |
| 3 | Legacy server t4g.micro | 0.13 | 0.13 | Hours switched on | $0.0084/hour | 0.5 h/day x 30.42 = 15.21 h x 0.0084 (CPU datapoints: on 17:55-18:25 Austin each day; Cost Explorer: 1.42 h in 3 days) |
| 4 | Legacy server public IPv4 | 0.08 | 0.08 | Hours switched on | $0.005/hour | 15.21 h x 0.005 (Cost Explorer VPC charge = 1.43 h in 3 days) |
| 5 | S3: receipts, web pages, backups | 0.07 | 0.26 | One write per receipt, plus fixed listing/reads | $0.005/1,000 writes; $0.0004/1,000 reads; $0.023/GB-month | 0.6 MB stored (s3 ls); ~4,300 receipt writes/mo = 0.02; monthly pace from Cost Explorer $0.0066 in 3 days = 0.07 |
| 6 | Lambda `novapay-status` (every 5 min) | 0.07 | 0.07 | Fixed schedule; 2.2 s per check | $0.0000133334/GB-s (Arm); $0.20/million requests | 8,760 runs x 2.2 s x 0.25 GB = 4,820 GB-s (AWS/Lambda metrics; scheduler rate(5 minutes)) |
| 7 | Lambda `novapay-api` (payments code) | 0.03 | 0.28 | Calls x 2.8 s each | same as above | 2,920 calls/mo, 2,060 GB-s (AWS/Lambda, Dec 10-12; 256 MB, arm64 from list-functions) |
| 8 | DynamoDB, 4 tables, on-demand | 0.00 | 0.04 | Writes | $0.625/million writes; $0.125/million reads; storage $0 for first 25 GB | 6,671 writes/mo; ~0 reads; 0.0002 GB (describe-table PAY_PER_REQUEST; ConsumedWriteCapacityUnits) |
| 9 | CloudFront `E3PU35NGUY53VJ` | 0.00 | 0.03 | Requests and data sent | $0.01/10,000 HTTPS requests; $0.085/GB (US) | 1,597 requests, 0.02 GB/mo (AWS/CloudFront metrics) |
| 10 | EventBridge bus `novapay` | 0.00 | 0.02 | Events published | $1.00/million custom events | 2,231 events/mo (AWS/Events PutEvents) |
| 11 | API Gateway HTTP API `novapay-api` | 0.00 | 0.01 | Requests | $1.00/million requests | 750 requests/mo (AWS/ApiGateway Count) |
| 12 | EventBridge Scheduler (3 schedules) | 0.00 | 0.00 | Runs | $0 for the first 14 million runs | 10,980 runs/mo (scheduler get-schedule) |
| | **NovaPay product total** | **2.12** | **2.67** | | | |
| | Not the product: secret `novapay-agent-key` (platform stack) | 0.40 | 0.40 | 1 secret | $0.40/secret-month | list-secrets (name only) |
| | Not the product: Lambda `novapay-platform` | 0.00 | 0.00 | Excluded: the bootcamp tool's own function | | 2 runs in 3 days |
| | **Account total incl. platform** | **2.52** | **3.07** | vs **$50.00** budget | | |

## The 3 biggest cost drivers, in plain words
1. **Alarms are paid per alarm, not per use** ($1.10). Eight alarms and one custom disk metric cost the same with
   zero or a million customers. Today the free allowance absorbs them (Cost Explorer billed CloudWatch $0.00).
2. **The old payouts server's disk is paid 24/7** ($0.64 of the server's $0.84). The server itself is cheap only
   because it runs about 30 minutes a day.
3. **At 10x, the payments code and receipts grow** (Lambda $0.03 to $0.28, S3 $0.07 to $0.26). Each payment call
   takes 2.8 s on average, so it costs more than an API call should; faster code is the cheapest saving.

## Cost risks
- **Legacy server left on.** Only the idle-stop alarm switches it off. If that fails, it runs 730 h: 730 x
  ($0.0084 + $0.005) = **$9.78/month**, $10.42 with the disk: 5x today's whole bill. Owner: Priya Raman.
- **No limit and no alarm on the API (risk R7).** Anyone can call it. Each million payment-like requests costs about
  **$18.32** (CloudFront 1.00 + API 1.00 + Lambda 9.60 + S3 receipt 5.00 + DynamoDB 1.43 + logs 0.28), so about
  2.7 million requests reach $50. None of the 8 alarms watches the API, so nobody would see it.
- **The $50 hard stop is an outage switch.** Budget alerts e-mail at $25 and $40 spent and at a $50 forecast; at
  $50 two automatic actions run (an SSM document and an IAM deny policy). Billing data lags hours behind, so a fast
  flood would only be seen late, and the stop would take NovaPay down for customers.
- **Free allowance hides the list price.** Real bill pace today is about $1.17/month (Cost Explorer: $0.1153 in 3 days);
  list price is $2.52. Plan with list price.
- **Fixing R5 (backups) adds cost.** DynamoDB point-in-time recovery is $0.20/GB-month (Price List): under $0.01
  today for 0.0002 GB. Cost is not a reason to skip it. Needs Rachel Kim's OK as a monthly cost.
- **Logs kept forever:** `/aws/lambda/novapay-api` has no retention, so storage grows every month (tiny today).
- **Unexplained charge:** Cost Explorer shows AWS Payment Cryptography $0.0004 this month; our agent cannot list it
  (AccessDenied). Ask the platform owner.

## Assumptions
- "Today" = average of the 3 full days since the stack was created (Dec 10-12, UTC) from CloudWatch, x 30.42 days.
  Dec 10 includes one-time setup writes, so DynamoDB is slightly high.
- "10x" = 10x payment traffic: API requests, payments Lambda calls, DynamoDB writes, receipts, CloudFront, events,
  payments logs. Fixed items stay flat: status checks, schedules, alarms, the disk, the secret.
- The legacy server still runs 0.5 h/day at 10x (payout batch fits in one wake-up); if it needed 1 h/day, add $0.20.
- S3 request counts are not published (no request metrics), so S3 uses the Cost Explorer pace; the receipt-write
  part (1 write per payment) is the part scaled x10.
- Lambda bills rounded duration; we used measured total duration. No provisioned concurrency (checked).
- Prices are on-demand list prices from `aws pricing get-products` on 2026-12-13, without the free allowance and without tax.
- Sources: CloudWatch get-metric-statistics, describe/list calls, and one Cost Explorer call ($0.01), Dec 1-12.
