# NovaPay — AI-Agent-Driven Architecture Review & Cost Model on AWS

**Role:** Cloud Architect

Hands-on engagement based on a real fintech scenario: an architecture review of a payments platform deployed in
my own AWS account, led by directing a team of AI agents (Claude Code).

![The platform's architecture, with the single point of failure in red](novapay (2).png)

## The problem
The platform had no architecture documentation: no diagram, no recorded decisions, no idea of the monthly cost. The
CTO (the stakeholder in this scenario) needed to understand how it works, what it costs and what could break, in one
afternoon, explained in one page.

## What I did
- Directed a team of role agents in Claude Code, each one a file in `.claude/agents/`, with a written memory
  (`CLAUDE.md`).
- Kept the review strictly read only: a hook in the repository (`.claude/settings.json`) blocks every AWS command that
  would change something, and I tested it.
- Had the `cloud-architect` agent discover the platform from the account itself (the CloudFormation stack, its
  resources and the `project=novapay` tags) and draw it as code (Python `diagrams`, real AWS icons, plus a draw.io copy),
  with the source of every box.
- Had the `cost-analyst` agent build a cost model from the AWS Price List: unit price, usage, monthly total, source.
- Reviewed every plan before approving it, challenged the conclusions and checked the evidence myself.
- Wrote the findings for the CTO in business terms: one page, every number with its source.

## Results
- **Found an undocumented single point of failure:** one legacy EC2 server is the only thing that pays the merchants
  every evening at 18:00. Proven with three pieces of evidence: [its start-up script, the schedule that wakes it, every
  payout record].
- **Flagged 3 risks in red on the diagram:**

| Risk | What it would cost the business |
|---|---|
| No second server: a single point of failure | [your sentence, e.g. if it dies, no merchant is paid that evening] |
| Backups stopped [N] days ago (copy N from your findings) | [...] |
| Admin page and SSH open to the internet | [...] |

- **Cost model:** about [$… a month] in total (copy it from your `architecture/PRICES.md`); the biggest cost driver:
  [the legacy server, about … of the total].

| Piece | Per month |
|---|---|
| [the most expensive piece] | [$...] |
| [...] | [$...] |
| **Total** | [$...] |

- **Delivered:** the diagram as code, `PRICES.md` and `ARCHITECTURE.md` ("How NovaPay works", one page for the CTO),
  versioned on GitHub.

## Evidence
| What it shows | Screenshot |
|---|---|
| The agent's plan and my "go" | ![plan](01-plan-and-go.png) |
| The agents, CLAUDE.md and the read-only hook | ![hook](02-agents-claude-md-hook.png) |
| The hook blocking a change | ![blocked](03-hook-blocks-a-change.png) |
| The price table | ![prices](05-prices.png) |
| The one page for the CTO | ![architecture](06-architecture-md.png) |

## How it works
1. The platform runs in my own AWS account (one CloudFormation stack).
2. The agents get their own limited AWS identity, read only, plus a hook that blocks every change.
3. The `cloud-architect` agent discovers and draws the platform; I review its plan, then approve.
4. The `cost-analyst` agent prices it; the risks go in red; the one page goes to the CTO.

## What I learned
- [one thing about directing AI agents in an architecture review]
- [one thing about guardrails: read only and the hook]
- [one thing about presenting risks and costs to a leader]

## Stack
AWS (CloudFormation, CloudFront, S3, API Gateway, Lambda, DynamoDB, EventBridge, CloudWatch, EC2, Price List) ·
Python `diagrams` · draw.io · Claude Code · AI agents · Git/GitHub

---
[Your name] · [your LinkedIn link]

Built hands-on during the AI Agents Bootcamp (The Cloud Bootcamp).
