# How NovaPay works

For Dana Brooks, CTO. As of 2026-12-15, read only, us-east-1, account 169754056255 (CLAUDE.md §5, STS get-caller-identity).

![NovaPay architecture](novapay.png)

Red frame = a risk (R1–R13). The darkest red frame = the single point of failure. You can edit the diagram in [novapay.drawio](novapay.drawio), and the code that draws it is [diagram.py](diagram.py).

## How a payment flows

1. **The customer opens `/pay`** on their phone (for example, buying at Bean & Bloom Coffee).
2. **CloudFront** (AWS's front door and cache, `E3PU35NGUY53VJ`) sends the web pages from a private storage bucket. It forwards every `/api/*` call to the payments API (cloudfront get-distribution-config).
3. **HTTP API `novapay-api`** (API Gateway, the door for app calls) has one open route, `ANY /api/{proxy+}`, with no login check. It hands every call to the code (apigatewayv2 get-routes).
4. **Lambda `novapay-api`** (code that runs only when called) does all of the money work: payments, refunds and payouts (apigatewayv2 get-integrations).
5. **It saves the payment** in the database (DynamoDB table `novapay-payments`), adds an entry to the money journal `novapay-ledger`, and writes a receipt file to the S3 bucket `novapay-receipts-*`. It also sends an event to the bus `novapay`, but nothing listens to that bus (events list-rules: 0 rules).
6. **Every evening, an old server pays the merchants.** The schedule `novapay-wake-legacy` switches the server `novapay-payouts-legacy` on at 17:55 Austin time (reliability.md §1 S3). At 18:00 a timer file on the server (cron) calls `/api/payouts/run`, and the code writes the payout rows to `novapay-payouts`. The server is on from about 17:55 to 18:21 each day (CloudTrail start/stop pairs; PRICES.md row 5). This server is the **only** thing that starts payouts. The account has 3 schedules (status checks, practice traffic, wake-legacy) and 0 EventBridge rules (events are messages between services), and none of them calls payouts (scheduler list-schedules, events list-rules, 2026-12-15). The server is tagged `managed-by=hand` and is not part of the CloudFormation stack, but the bootcamp's `novapay-platform` function actually created it on 2026-12-10 00:48:33 UTC (ec2 describe-instances tags; CloudTrail RunInstances).

## What it costs

At list price (AWS's published price, before free allowances), NovaPay costs **$2.31 a month**, which is 4.6% of the $50 budget. The whole account, including the bootcamp tool's own pieces, costs $2.71 (PRICES.md). After AWS's free allowance, the real bill is about **$0.84 a month** (PRICES.md, "Free allowance"). The top 3 items are always-on parts, not customers:

- 8 alarms: $0.80
- the legacy server's disk: $0.64
- 1 custom disk metric: $0.30

All three come from PRICES.md rows 1–3. Things that are always on make up 89% of the bill (PRICES.md), and 10 times the traffic adds only about $0.45 (PRICES.md, assumptions). Details: [PRICES.md](PRICES.md), [costs.md](costs.md).

## Risks

| | Risk | What it would cost us |
|---|---|---|
| 🔴 | **SPOF: one server pays everyone** | If it dies, no merchant is paid and nobody is told: it is the only payout trigger (3 schedules, 0 rules, none call payouts; scheduler/events lists, 2026-12-15). |
| 🔴 | **R1 Merchants paid twice** | Two cron files both run at 18:00. 24 rows, 2 per date Dec 3–14, so **$3,148.34 overpaid** through Dec 14, with about $344 more every evening (novapay-payouts scan, 2026-12-15; reliability.md §3 F1 had $2,440.50 for Dec 3–12). |
| 🔴 | **R2 Old server, one zone, no copy** | It runs in 1 zone, termination protection is off, there are 0 snapshots, and the disk is 93% full. Rebuilding would take hours to days (reliability.md §1 S1–S2, §3 F2–F3). |
| 🔴 | **R3 Doors open to the internet** | The firewall `novapay-legacy-sg` opens login port 22 and admin port 8081 to everyone (0.0.0.0/0), and root login is allowed (security review, 2026-12-15). |
| 🔴 | **R4 Receipts are public** | 563 customer receipts can be read by anyone, about 72 more each day (PRICES.md row 9). |
| 🔴 | **R5 No backups of money data** | One mistake or one stack delete would erase every payment, refund, payout and ledger record, and we could never get them back (reliability.md §2, §3 F4). |
| 🔴 | **R6 Nobody is told** | None of the 8 alarms sends a message, and "no data" counts as OK (cloudwatch describe-alarms; reliability.md §3 F2). |
| 🔴 | **R7 Open API, tiny limit** | Anyone can call the API. Above about 3.5 calls a second, every customer gets errors (only 10 runs of the code at once; reliability.md §4). A flood costs about $18.32 per million requests (costs.md, cost risks). |
| 🔴 | **R8 Admin page can redirect payouts** | Port 8081 has a hard-coded 'admin' login and a "Change payout account" form. One evening's batch is $344.25 per run (novapay-payouts scan, Dec 14). |
| 🔴 | **R9 Secrets in plain text** | `LEGACY_TOKEN` and the admin password sit in the server's startup script (user data). Anyone who can read them can start payouts (security review, 2026-12-15; reliability.md §3). |
| 🔴 | **R10 No record of who did what** | 0 CloudTrail trails (audit logs of AWS actions) and 0 VPC flow logs (network logs), so we would not notice a break-in (cloudtrail describe-trails, ec2 describe-flow-logs, 2026-12-15). |
| 🔴 | **R11 The books do not match** | The ledger has 10 payout rows worth $3,386.48, but `novapay-payouts` holds $6,296.68, so **$2,910.20 is missing from the books** (dynamodb scans, 2026-12-15). |
| 🔴 | **R12 Wake-up fails silently** | The schedule retries 185 times but has no dead-letter queue (a place where failed attempts are kept), so a missed evening goes unseen (reliability.md §1 S3). |
| 🔴 | **R13 No rollback** | The code has 1 version and 0 aliases, so a bad deploy cannot be undone quickly (reliability.md §1 S5). |

Full scenarios: [reliability.md](reliability.md) §3.

## What we recommend looking at first

These are recommendations only. Our team reads the account and changes nothing. Approvers come from POLICY.md §6.

1. **Stop the double payouts.** Remove the second cron file (Priya Raman), and make `/api/payouts/run` refuse to pay the same merchant twice for the same date (Mei Chen). Then recover the overpaid money (Mei Chen). Added cost: $0.00 a month (reliability.md §5 #1).
2. **Rotate `LEGACY_TOKEN` and the admin password, and close ports 22 and 8081** (Sam Okafor for security and anything public; Priya Raman for the server). Added cost: not priced in reliability.md.
3. **Turn on backups:** point-in-time recovery (lets you rewind a table to an earlier moment) and deletion protection on the 4 tables, versioning on receipts (keeps old copies of files), and `Retain` in the template. Then **test one restore** (Luis Ortega, and Rachel Kim for the monthly cost). Added cost: under $0.01 a month (reliability.md §5 #2).
4. **Make alarms reach a person.** Send them to on-call, and add an alarm for "no payout row by 18:10" (Priya Raman, and Rachel Kim for the cost). Added cost: $0.30 a month (reliability.md §5 #3).
5. **Reconcile the ledger with the payouts table** so the $2,910.20 gap is explained (Mei Chen). Added cost: none in AWS, because this is a data check.

## What we don't know yet

- What the legacy server's IAM role (its AWS permissions) can do. Our agent was denied.
- Whether GuardDuty (AWS threat detection) is on. Our agent was denied.
- A KMS key `771a0689…` that we cannot describe. If it is a customer-managed key, it adds $1.00 a month (PRICES.md, assumptions).
- Whether a root password is actually set. The startup script allows root login, but that does not show whether a password exists.
- An unexplained AWS Payment Cryptography charge of $0.0004 (costs.md, cost risks).
- What is on the legacy disk now. Finding out needs SSM (remote command access) on a running server.
- Whether the custom metric costs $0.30 or about $0.01 a month, because AWS charges only for the hours it gets data (PRICES.md, assumptions).
- The "2021" history appears only in code comments. The stack was created on 2026-12-10 (PRICES.md).
