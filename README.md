# NovaPay: AI-Agent-Driven Architecture Review & Cost Model on AWS

**Role:** Cloud Architect

Hands-on engagement based on a real fintech scenario: an architecture review of a payments platform deployed in
my own AWS account, led by directing a team of AI agents (Claude Code).

**Headline findings**
- One undocumented legacy server is the only thing that pays merchants, with no second server and no alert if it fails.
- That same server has been running the evening payout **twice**: **$3,148.34 overpaid** in 12 days.
- There is no working backup of anything. The server's own last backup was 42 days old and could not be restored.
- The five fixes I would make first add only about **$0.70 a month**.
- The whole platform costs **$2.31 a month** at list price, and monitoring, not customer traffic, is the biggest cost.

*NovaPay, its people and its payment data are part of the scenario. The AWS resources, usage and prices are real.*

![The platform's architecture, with the single point of failure in red](novapay.png)

## The problem
The platform had no architecture documentation: no diagram, no recorded decisions, no idea of the monthly cost. The
CTO (the stakeholder in this scenario) needed to understand how it works, what it costs and what could break, in one
afternoon, explained in one page.

## What I did
- Directed a team of role agents in Claude Code, each one a file in `.claude/agents/`, with a written memory
  (`CLAUDE.md`).
- Kept the review strictly read only: a hook in the project's Claude Code settings (`.claude/settings.json`) blocks
  every AWS command that would change something, and I tested it.
- Had the `cloud-architect` agent discover the platform from the account itself (the CloudFormation stack, its
  resources and the `project=novapay` tags) and draw it as code (Python `diagrams`, real AWS icons, plus a draw.io copy),
  with the source of every box.
- Had the `cost-analyst` agent build a cost model from the AWS Price List: unit price, usage, monthly total, source.
- Had the `reliability-architect` agent trace what fails, how anyone would find out, and how long recovery takes.
- Reviewed every plan before approving it, challenged the conclusions and checked the evidence myself.
- Wrote the findings for the CTO in business terms, with the source of each number.

## Results

### An undocumented single point of failure
One legacy EC2 server is the only thing that pays the merchants, every evening at 18:00. The evidence:
- **Its start-up script**, and the timer on the server that calls the payout API at 18:00.
- **The schedule that wakes it** at 17:55. The account has three schedules and no event rules, and nothing else in
  them triggers payouts.
- **The payout records**, which also showed two payouts per date instead of one.

### 13 risks, plus the single point of failure, flagged in red
The ones I would put in front of a CTO first:

| Risk | What it would cost the business |
|---|---|
| **Single point of failure:** one server, one zone, no snapshot, disk 93% full | If it dies, no merchant is paid and nobody is told. Rebuilding it would take hours to days. |
| **The evening payout runs twice:** two scheduled jobs both fire at 18:00, and the API accepts both | $3,148.34 overpaid from Dec 3 to 14, growing by about $344 every evening. |
| **No working backups:** the backup script copies to a bucket that does not exist, the server's last backup is 42 days old (as of Dec 13) and cannot be restored, and the database tables have none | One mistake could permanently erase every payment, refund, payout and ledger record. |
| **Admin page and SSH open to the internet** | An intruder could use the admin page to redirect merchant payouts to another account. |
| **Customer receipts are public** | 563 receipts can be read by anyone, with about 72 more added each day. |
| **The books do not match** | $2,910.20 of payouts is missing from the ledger. |

All of the risks are in [ARCHITECTURE.md](ARCHITECTURE.md), and the failure scenarios and recovery times behind them are in
[reliability.md](reliability.md).

### What I would fix first
| # | Fix | Added cost per month |
|---|---|---:|
| 1 | Stop the double payout: remove the second job, and make the API refuse to pay a merchant twice for the same date | $0.00 |
| 2 | Back up the payment data, then test one restore | under $0.01 |
| 3 | Make the alarms reach a person, and add three: API errors, throttling and "no payout by 18:10" | $0.30 |
| 4 | Raise the limit of 10 simultaneous function runs, and throttle the public API | $0.00 |
| 5 | Protect the legacy server now (snapshot, termination protection), then replace it with a scheduled function | $0.40 |
| | **Total** | **about $0.70** |

Alongside these, the security fixes: rotate the exposed credentials and close the two open ports.

### Cost model: $2.31 a month
That is the list price before AWS's free allowance, and 4.6% of the $50 monthly budget. After the free allowance, the
bill is about $0.84 a month.

| Piece | Per month | Share |
|---|---:|---:|
| **CloudWatch monitoring** (8 alarms $0.80, 1 custom metric $0.30, API requests $0.26) | $1.36 | 59% |
| **Legacy server** (disk $0.64, compute $0.11, public IP $0.07) | $0.82 | 35% |
| **Everything else** (Lambda, S3, DynamoDB, API Gateway, CloudFront and the rest) | $0.13 | 6% |
| **Total** | **$2.31** | **100%** |

- **Biggest cost driver:** CloudWatch monitoring. None of the 8 alarms it pays for sends a message to anyone.
- **At 10 times the traffic,** the bill rises by only about $0.45 a month, because most of the cost is always on.

Unit prices, usage and sources for every line are in [PRICES.md](PRICES.md). The first estimate ($2.12) and the cost risks
are in [costs.md](costs.md).

## Deliverables and evidence
| What it is | Where |
|---|---|
| "How NovaPay works", the CTO briefing: payment flow, cost, risks, recommendations and open questions | [ARCHITECTURE.md](ARCHITECTURE.md) |
| The cost model, with the price and usage source of every line | [PRICES.md](PRICES.md) |
| The reliability review: single points of failure, backups, failure scenarios and growth limits | [reliability.md](reliability.md) |
| The first cost estimate, at today's traffic and at 10 times the traffic, with the cost risks | [costs.md](costs.md) |
| The architecture diagram, with every risk framed in red | [novapay.png](novapay.png) |
| The full diagram as code (Python), adding the network, identity and budget pieces, with the AWS source of every box | [diagram.py](diagram.py) |
| The editable copy of the full diagram (draw.io) | [novapay.drawio](novapay.drawio) |

**The agent team and the `cloud-architect` agent's read-only rules**

![The agent files and the cloud-architect agent's definition](01-plan-and-go.png)

**The read-only hook blocking a live test of aws ec2 stop-instances, even with Claude Code's permission prompts turned off**

![The guard's message for a blocked aws ec2 stop-instances command](03-hook-blocks-a-change.png)

## How it works
1. The platform runs in my own AWS account: one CloudFormation stack, plus the legacy server, which sits outside it.
2. The agents get their own limited AWS identity, read only, plus a hook that blocks every change.
3. The `cloud-architect` agent discovers and draws the platform; I review its plan, then approve.
4. The `cost-analyst` agent prices it, and the `reliability-architect` agent works out what happens when each piece fails.
5. The risks go in red on the diagram, and the briefing goes to the CTO.

## What I learned
- **Directing AI agents:** agents do the discovery fast, but every claim needs a source I can check. Pricing four full
  days of measured usage moved the estimate from $2.12 to $2.31 a month and exposed a cost the first version had missed.
- **Guardrails:** telling an agent "read only" is an instruction; a limited AWS identity and a hook enforce it. When I
  tested the hook with a command to stop the server, it was blocked before it reached AWS.
- **Presenting to a leader:** "two scheduled jobs" means little to a CTO; "$344 overpaid every evening" gets a decision.
  Choosing what matters, and saying it in business terms, is still the architect's job.

## Stack
AWS (CloudFormation, CloudFront, S3, API Gateway, Lambda, DynamoDB, EventBridge, CloudWatch, EC2, Price List) ·
Python `diagrams` · draw.io · Claude Code · AI agents · Git/GitHub

---
GitHub: [malcatraz](https://github.com/malcatraz)

Built hands-on during the AI Agents Bootcamp (The Cloud Bootcamp).
