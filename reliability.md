# NovaPay reliability review: what can break, and how fast we recover

For Dana Brooks (CTO), from the Architecture & Leadership reliability architect. Read only, us-east-1, 2026-12-13.
Builds on `architecture/novapay.png` (risks R1-R7) and `architecture/costs.md` (prices). Every number says where it came from.

**Bottom line:** checkout runs on managed AWS services and is fairly sturdy. **Payouts and money data are not.**
Merchants are being paid twice every evening right now. There is no working backup of anything. Nobody is told when
something breaks. If the old payouts server dies at 17:59, nobody finds out until a merchant calls. At 10x traffic, the
first thing to break is a hidden limit: **only 10 Lambda functions can run at once in this whole account.**

## 1. Single points of failure (one box dies, everything behind it stops)

| # | Box | What stops if it dies | Evidence |
|---|---|---|---|
| S1 | Legacy server `novapay-payouts-legacy` (one t4g.micro, one AZ `us-east-1a`) | All evening payouts | describe-instances: no Auto Scaling group, termination protection **off**, disk set to be **deleted with the server**, built by hand (tag `managed-by=hand`) |
| S2 | Its 8 GB disk | The server's config, cron files and logs. No copy exists | describe-snapshots: **0** snapshots in the account; no own AMIs |
| S3 | Wake-up schedule `novapay-wake-legacy` (17:55 America/Chicago) | Payouts. If it fails, the server stays off | scheduler get-schedule: 185 retries, **no dead-letter queue**, so failures are silent |
| S4 | Lambda concurrency pool: **10 at once for the whole account** | Checkout, refunds and payouts all at once (status checker and tool share it too) | lambda get-account-settings: `ConcurrentExecutions 10` |
| S5 | One function `novapay-api` for every money operation, `$LATEST` only | Everything, after one bad deploy. No earlier version to roll back to | list-versions: 1 version, 0 aliases |
| S6 | Stack `novapay`: tables and buckets have no `DeletionPolicy: Retain` | Deleting the stack (e.g. `novapay destroy`) deletes all money data | cloudformation get-template |
| S7 | The $50 hard stop | NovaPay access. At $50 it automatically applies an IAM deny policy and runs an SSM document | budgets describe-budget-actions: 2 AUTOMATIC actions at 100% |
| S8 | Region us-east-1 | Everything. We accept this at NovaPay's size | all resources in one region |

## 2. Backups: do they exist, how old, ever restored?

| Store | Backup today | Newest copy | Ever restored? | Source |
|---|---|---|---|---|
| 4 DynamoDB tables (payments 424 rows, ledger 230, refunds 4, payouts 20) | **None.** PITR disabled, deletion protection off, 0 on-demand backups | none | no | describe-continuous-backups, describe-table, list-backups. AWS Backup: we cannot read it (AccessDenied) |
| S3 receipts (430 files, 0.5 MB) | **None.** Versioning never enabled | none | no | get-bucket-versioning (empty), no replication |
| S3 backups bucket | Empty, 0 objects | none | n/a | s3 ls |
| Legacy disk | **None that works.** The 02:00 backup script copies to bucket `novapay-backups-old`, which **does not exist**. It also runs while the server is off (on only 17:55-18:25). The "backups" on the disk are seven 2 KB files of random bytes, 40-46 days old | 42 days (heartbeat `backup_age_days: 42`) | could not be restored | instance user data (read with secrets redacted); s3api get-bucket-location: NoSuchBucket; SSM `/novapay/legacy/heartbeat` |

**RPO/RTO today** (RPO = how much data we would lose; RTO = how long until it works again)

| Store | AZ or hardware failure | Deleted or overwritten by mistake (human, bad code, stack delete) |
|---|---|---|
| DynamoDB tables | RPO 0, RTO 0 (AWS keeps 3 AZ copies) | **RPO = all data, RTO = never.** We could recreate an empty table in minutes, but the history of what merchants are owed is gone |
| S3 receipts | RPO 0, RTO 0 (S3 is multi-AZ) | **RPO = every overwritten or deleted receipt, RTO = never** |
| S3 web pages | RPO 0 | Can probably be redeployed by the platform (not tested) |
| Legacy disk | AZ `1a` lost: **RPO = the whole disk; RTO = hours to days** (no snapshot, no code, so it is rebuilt from user data, if the instance still exists) | Same. Money records are **not** on this disk: payouts are stored in DynamoDB by the API (user data: the server only POSTs `/api/payouts/run`) |

## 3. Failure scenarios

| # | What fails | How likely | Impact on merchants / money | How we find out today | Recovery today (data lost) | Smallest fix (approver, POLICY.md §6) |
|---|---|---|---|---|---|---|
| F1 | **Double payout (R1)**: two cron files both call `/api/payouts/run` at 18:00, and the API does not refuse the second call | **Happening every night**: 10 of 10 evenings Dec 3-12 | **244,050 cents ($2,440.50) overpaid** to Bean & Bloom so far (`/api/payouts`, summed by date); 205,938 cents ($2,059.38) in the last 7 days (status page) | Only if someone opens the status page. No alarm | Continues until fixed. Money must be recovered from the merchant | Delete `/etc/cron.d/payouts-old` (**Priya Raman**). Make the payouts API refuse a second run for the same merchant and date (**Mei Chen**) |
| F2 | Legacy server does not wake or run at 18:00 (no capacity in `1a`, hardware fault, stopped or terminated by mistake, schedule failure) | Low per night, but it gets 365 tries a year with no second server | **No merchant paid that evening** | **Nobody.** The status-check alarm treats "no data" as OK and notifies no one; a server that is off sends no data. A merchant calls | Server healthy but late: someone with the token triggers the payout by hand, in minutes, but there is no runbook. Terminated: disk deleted with it, no snapshot, no code, so **hours to days** | Termination protection + snapshot + "recover" action on the status-check alarm (**Priya**); an alarm "no payout row by 18:10" (**Priya**, logic **Mei**) |
| F3 | Legacy disk fills up (93% now; heartbeat) | Low-medium. The visible debug cron adds about 11 KB/day while the server runs (40 lines x ~90 B x 3 runs); the 97% alarm is ~340 MB away. But an OS update or other write could fill it fast | Payout job can fail, or run without a log | Disk alarm at 97% notifies nobody and only sees data 30 min a day | Clean up by SSH, which is itself open to the internet (R3). Under 1 h if someone knows how | Rotate or stop the debug log (**Priya**) |
| F4 | Money table deleted or corrupted (bad deploy, wrong script, stack delete) | Low, but nothing protects against it | **We lose the record of every payment, refund, payout and ledger entry** | Checkout errors, which nobody is told about (F5) | **Never** (no PITR, no backup) | PITR + deletion protection on 4 tables, `Retain` in the template, then **test one restore** (**Luis Ortega**; cost **Rachel Kim**; data **Mei**) |
| F5 | Checkout breaks (bad code, permission error) | Medium over a year (every deploy is a risk: one version, no rollback) | Customers cannot pay; merchants lose sales | **Nobody**: no alarm on the API, no API access logs (get-stages), status page only | Redeploy old code, if someone has it: hours | API 5xx and latency alarm to a person (**Priya**); publish versions and an alias for rollback (**Luis**) |
| F6 | More than 10 Lambda calls at once (busy lunch, abuse of the open API, R7) | Medium at 10x; high under abuse | Calls get errors for **every** customer, including the 18:00 payout run | Nobody: throttle metrics exist but there is no alarm on them | Ends when traffic drops | Ask AWS to raise the quota to its normal 1,000 (free) (**Luis**); stage throttle on the API (**Sam Okafor**) |
| F7 | $50 hard stop fires | Low today ($0.12 spent, `novapay status`). A flood is capped at ~3.5 calls/s by S4, which costs ~$5.57/day at costs.md's $18.32 per million, so about 9 days to $50 | Access blocked; NovaPay may go down | Budget e-mails at $25/$40 (costs.md) | Until a human removes the deny policy | Keep the stop, but alarm on traffic first (**Rachel Kim**) |

**Secrets found by accident (not repeated here):** the legacy server's EC2 *user data* holds the payout token
(`LEGACY_TOKEN`) and the admin page's default password in plain text. Anyone who can read the instance can see them.
**Sam Okafor** should have both rotated. The same token is a Lambda environment variable (name only checked).

## 4. 10x traffic: what breaks first, and at what number

| Measure (CloudWatch, Dec 10 00:00 to Dec 13 05:00 UTC) | Today | 10x |
|---|---:|---:|
| `novapay-api` calls | 311 (0 errors, 0 throttles) | ~3,110 |
| Busiest minute | 9 calls (Dec 10); 6 (Dec 12) | 60-90 calls = 1.0-1.5/s |
| Busiest hour | 53 calls (Dec 12) | 530 |
| Time per call: average / p99 / max | 2.84 s / 4.37 s / 5.78 s | same code, same time |
| Lambda running at once, peak | 2 | about 3-4 on average, about 7 at p99, in the busiest minute (rate x time per call) |

1. **First to break: the 10-at-once Lambda limit (S4).** It runs out at **10 / 2.84 s = 3.5 calls/s (211/minute)**
   sustained, or 137/minute at p99 speed: **15-23x today's busiest minute.** At 10x, the busiest minute averages
   below that, but any 11 calls landing within about 3 seconds get errors. The fix is free: a quota request.
   Making each call faster (2.84 s is slow for a payment) also raises the ceiling.
2. **Then the payout run.** All payouts run in **one** API call: Lambda timeout **15 s**, API timeout **30 s**, server
   timeout 30 s (get-function-configuration, get-integrations, user data). With 10x merchants, if the run takes
   over 15 s it stops halfway. With no protection against a second run (F1), a retry pays some merchants twice.
   **Mei Chen should measure the time per merchant before growth.**
3. **Not a problem at 10x:** DynamoDB on-demand (pays per use; throttle alarms exist but tell nobody), S3,
   CloudFront, API Gateway (no stage limit; the account limit is far above our numbers), and the legacy server's
   size (it only sends one HTTP request; it does no work).

## 5. Top 5 fixes, ranked (monthly cost uses costs.md prices)

| Rank | Fix | Removes | Added $/month | Approver |
|---|---|---|---:|---|
| 1 | Stop double payouts: delete the second cron file **and** make `/api/payouts/run` pay each merchant at most once per date. Recover the 244,050 cents | F1 (R1) | 0.00 | Priya Raman (cron), Mei Chen (money) |
| 2 | Back up money data: PITR + deletion protection on 4 tables, `Retain` in the template, versioning on receipts. **Then do one test restore** | F4, S6 (R5) | < 0.01 (PITR $0.20/GB-month x 0.0002 GB; S3 $0.023/GB-month x 0.0005 GB) | Luis Ortega; Rachel Kim (monthly cost) |
| 3 | Make alarms reach a person: one SNS topic with on-call e-mail on all 8 alarms, plus 3 new ones (API 5xx, Lambda throttles, "no payout by 18:10", treating missing data as **breaching**) | F2, F3, F5, F6 detection (R6) | 0.30 (3 x $0.10/alarm); SNS e-mail is within AWS's free tier (not priced here) | Priya Raman; Rachel Kim |
| 4 | Raise Lambda concurrency from 10 to 1,000; add a stage throttle on the API | F6, S4 (R7) | 0.00 | Luis Ortega; Sam Okafor (throttle, public API) |
| 5 | Protect the legacy server **now**: snapshot, termination protection, keep its disk if it is terminated, auto-recover. **Later**, replace it with Scheduler -> Lambda | F2, S1-S3 (R2) | 0.40 snapshot (8 GB x $0.05/GB-month, Price List); retiring later saves 0.85 (costs.md rows 2-4) | Priya Raman; Luis Ortega; Dana Brooks (retire decision) |

Total added: about **$0.70/month**, against $2.12 today (costs.md) and the $50 budget.

**Recommendation and its conditions.** Do 1-4 this week; they are cheap and do not depend on each other.
On #5: retiring the server is the right goal, and it is easy, because the server only sends one HTTP request.
But **do not retire it until three things are true**:
(a) fix #1 is live, so the old and new triggers can run side by side without double-paying;
(b) the new trigger has run correctly in parallel with the old one **on at least two evenings**, with payout rows checked in cents;
(c) a rollback is written down (switch the old server's wake-up back on).
A migration nobody has tested twice is a risk too, even if it saves money.

*Checks made: DynamoDB describe-table/describe-continuous-backups/list-backups; S3 versioning/lifecycle/replication/object-lock;
EC2 describe-instances/-instance-attribute/-volumes/-snapshots/-images/-instance-status; CloudWatch describe-alarms and metrics;
SNS list-topics; Lambda configuration/concurrency/account settings; API Gateway stages/routes/integrations; Scheduler;
CloudFormation get-template; Budgets; SSM heartbeat; app `/api/payouts` and `/api/status`; Price List (free).
Cannot read (AccessDenied): AWS Backup, DLM, WAF, Service Quotas. No Cost Explorer call was made; no paid calls.*
