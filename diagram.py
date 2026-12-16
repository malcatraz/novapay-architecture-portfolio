"""NovaPay architecture, drawn from what was discovered in AWS account 169754056255, us-east-1 (read only).

Run:  ~/.venvs/diagrams/bin/python architecture/diagram.py   (from the repo root)
Out:  architecture/novapay.png      (the picture)
      architecture/novapay.drawio   (the editable copy, written from the SAME Graphviz layout, so the two always
                                     have the same boxes, frames and arrows)

Every box below was seen in the account (source in the comment above it).

2026-12-15 provenance pass (method, all read-only, us-east-1):
  1. CloudFormation stack `novapay`: describe-stacks (outputs; the AgentKey output value was NOT read) and
     list-stack-resources (58 resources). A box that comes from the stack names its LogicalId.
  2. Everything tagged project=novapay that is NOT in the stack: resourcegroupstaggingapi get-resources
     --tag-filters Key=project,Values=novapay, plus per-service checks the tagging API can miss
     (ec2 describe-instances / describe-volumes / describe-security-groups / describe-vpcs / describe-subnets /
     describe-internet-gateways / describe-route-tables, ssm describe-parameters, cloudfront list-functions,
     logs describe-log-groups, scheduler list-schedules, cloudwatch describe-alarms, secretsmanager describe-secret,
     budgets describe-budget-actions-for-budget, iam list-roles). Not in the stack: the legacy server, its disk and
     its firewall (managed-by=hand) and the two SSM parameters (no tags at all).
  Every existing box was re-checked and still exists. One correction: the wake-up schedule novapay-wake-legacy IS in
  the stack (LogicalId WakeLegacy); only the server, its disk and its firewall were made by hand.
  Secrets: no secret value, no Lambda environment value, no EC2 user data and no public IP was read or written.

Earlier history:
2026-12-13: first drawing. Labels for R2, R5, R6, R7 and the backup arrow corrected by the reliability review.
2026-12-15: the legacy server is drawn in red as the single point of failure for payouts.
2026-12-15: every known risk is framed in red (R1..R13). Re-checked read-only: 2 payouts per date
  Dec 3-14 (dynamodb scan novapay-payouts); disk 93-94% (CloudWatch DiskUsedPercent); SG 22 + 8081 from 0.0.0.0/0;
  0 CloudTrail trails, 0 VPC flow logs; receipts bucket IsPublic=True; PITR off, no versioning, no DeletionPolicy;
  8 alarms, only idle-stop has an action (EC2 stop), all notBreaching; Lambda account limit 10; API route auth NONE,
  no stage throttle; ledger 10 payout rows vs payouts 24; wake-up schedule has no dead-letter queue;
  novapay-api has only $LATEST and 0 aliases.
  R8 (admin page) and R9 (secrets in user data) come from the security review; root login (R3) too.
Red frame = a risk (R1..R13). Grey frame = the bootcamp tool's own pieces, not part of the product.
"""
import json
import os
import xml.etree.ElementTree as ET

from diagrams import Cluster, Diagram, Edge, Node
from diagrams.aws.compute import EC2, Lambda
from diagrams.aws.cost import Budgets
from diagrams.aws.database import Dynamodb
from diagrams.aws.general import Client, GenericFirewall, GenericSamlToken, MobileClient, User
from diagrams.aws.integration import Eventbridge, EventbridgeScheduler
from diagrams.aws.management import Cloudtrail, Cloudwatch, CloudwatchLogs, SystemsManagerParameterStore
from diagrams.aws.network import APIGateway, CloudFront, CloudFrontEdgeLocation, InternetGateway, PublicSubnet, VPC
from diagrams.aws.security import (IdentityAndAccessManagementIamPermissions, IdentityAndAccessManagementIamRole,
                                   KeyManagementService, SecretsManager)
from diagrams.aws.storage import EBS, S3

HERE = os.path.dirname(os.path.abspath(__file__))
RED = "#d0021b"
GREY = "#999999"


def risk(label, loc="t"):
    """A red frame around a risky piece. Label: one-line title + at most one short line."""
    return Cluster(label, graph_attr={"pencolor": RED, "penwidth": "3", "fontcolor": RED, "labelloc": loc,
                                      "fontsize": "14", "bgcolor": "#fff3f3", "style": "rounded"})


def plain(label, bg="#eef5fb"):
    return Cluster(label, graph_attr={"bgcolor": bg, "pencolor": "#99aabb", "style": "rounded"})


graph_attr = {"fontsize": "22", "pad": "0.6", "nodesep": "0.7", "ranksep": "1.1", "splines": "spline",
              "label": "NovaPay, us-east-1, discovered read-only; every box re-checked 2026-12-15 "
                       "(stack novapay + tag project=novapay). Red frame = risk (R1..R13). "
                       "Grey = the novapay tool's own pieces.",
              "labelloc": "t"}

with Diagram("NovaPay: how a payment flows", filename=os.path.join(HERE, "novapay"),
             show=False, direction="LR", outformat="png", graph_attr=graph_attr) as diagram:

    # not an AWS resource: the customer. Stack outputs BuyACoffee (/pay) and AppURL point the customer here.
    phone = MobileClient("customer's phone\n(Bean & Bloom buyer)", nodeid="phone")

    # apigatewayv2 get-routes: ANY /api/{proxy+} AuthorizationType NONE; get-stages: no throttle
    # lambda get-account-settings: ConcurrentExecutions 10
    with risk("R7: API open to anyone, only 10 Lambda runs at once\nno auth/WAF/throttle; errors above ~3.5 calls/s", loc="b"):
        # stack novapay: LogicalId Distribution (AWS::CloudFront::Distribution) E3PU35NGUY53VJ; output AppURL;
        # cloudfront get-distribution-config: origins web (S3, OAC) + api; /api/* -> api; no WebACL
        cdn = CloudFront("front door\nCloudFront E3PU35NGUY53VJ", nodeid="cdn")
        # stack novapay: LogicalIds HttpApi (AWS::ApiGatewayV2::Api) js3l3al7ih, HttpApiRoute, HttpApiStage
        # ($default), HttpApiIntegration (AWS_PROXY -> novapay-api), ApiInvokePermission (AWS::Lambda::Permission)
        api = APIGateway("payments API\nHTTP API novapay-api\nANY /api/{proxy+}", nodeid="api")

    # stack novapay: LogicalId RewriteFunction (AWS::CloudFront::Function) novapay-rewrite;
    # cloudfront get-distribution-config: FunctionAssociations viewer-request on the default behaviour
    rewrite = CloudFrontEdgeLocation("URL rewriter\nCloudFront function\nnovapay-rewrite", nodeid="rewrite")

    # stack novapay: LogicalIds WebBucket (AWS::S3::Bucket) novapay-web-169754056255, WebBucketPolicy,
    # WebOac (AWS::CloudFront::OriginAccessControl) ETJLO8DM08MC6 (private bucket, read only via CloudFront)
    web = S3("web pages\nnovapay-web-*", nodeid="web")

    with plain("Application (serverless)"):
        # stack novapay: LogicalId ApiFunction (AWS::Lambda::Function) novapay-api, python3.12, 256 MB
        # lambda list-versions-by-function: only $LATEST; list-aliases: 0
        with risk("R13: no rollback\nonly $LATEST, no versions"):
            app = Lambda("payments code\nLambda novapay-api", nodeid="app")
        # stack novapay: LogicalId EventBus (AWS::Events::EventBus) novapay; events list-rules: 0 rules
        bus = Eventbridge("event bus 'novapay'\n(nobody listens)", nodeid="bus")

    # stack novapay: LogicalIds ApiLogs, StatusLogs, PlatformLogs (AWS::Logs::LogGroup);
    # logs describe-log-groups: novapay-api retention not set (kept forever), status and platform 14 days
    logs = CloudwatchLogs("Lambda logs\n/aws/lambda/novapay-api (no expiry)\n"
                          "/aws/lambda/novapay-status (14 days)\n/aws/lambda/novapay-platform (14 days)",
                          nodeid="logs")

    # describe-continuous-backups: PITR DISABLED x4; describe-table: deletion protection off;
    # get-bucket-versioning: none; cloudformation get-template: no DeletionPolicy
    with risk("R5: no backups of money data\nno PITR, deletion protection, versioning, Retain"):
        # stack novapay: LogicalId PaymentsTable (AWS::DynamoDB::Table) novapay-payments (tag managed-by=platform)
        payments = Dynamodb("payments table\nnovapay-payments\n(card payments)", nodeid="payments")
        # stack novapay: LogicalId RefundsTable (AWS::DynamoDB::Table) novapay-refunds
        refunds = Dynamodb("refunds table\nnovapay-refunds", nodeid="refunds")
        # scan: ledger type=payout rows fewer than novapay-payouts rows (2026-12-15)
        with risk("R11: books don't match\nnot every payout is in the ledger"):
            # stack novapay: LogicalId LedgerTable (AWS::DynamoDB::Table) novapay-ledger
            ledger = Dynamodb("ledger table\nnovapay-ledger\n(money journal)", nodeid="ledger")
            # stack novapay: LogicalId PayoutsTable (AWS::DynamoDB::Table) novapay-payouts
            payouts_tbl = Dynamodb("payouts table\nnovapay-payouts\n(+2 rows every evening)", nodeid="payouts")
        # stack novapay: LogicalId BackupsBucket (AWS::S3::Bucket) novapay-backups-169754056255;
        # s3api list-objects-v2: no objects
        backups = S3("backups bucket\n(EMPTY)", nodeid="backups")

    # stack novapay: LogicalId ReceiptsBucket (AWS::S3::Bucket) novapay-receipts-169754056255;
    # s3api get-bucket-policy-status: IsPublic True (Principal * s3:GetObject receipts/*)
    with risk("R4: receipts bucket is public"):
        receipts = S3("customer receipts\nnovapay-receipts-*\n(grows with every payment)", nodeid="receipts")

    with plain("Evening payouts (server, disk and firewall made by hand, not in the stack)"):
        # scheduler get-schedule: DeadLetterConfig null, 185 retries
        with risk("R12: wake-up fails silently\nno dead-letter queue"):
            # stack novapay: LogicalId WakeLegacy (AWS::Scheduler::Schedule) novapay-wake-legacy;
            # scheduler get-schedule: cron(55 17 * * ? *) America/Chicago -> ec2:startInstances
            wake = EventbridgeScheduler("alarm clock\n17:55 Austin time\nnovapay-wake-legacy", nodeid="wake")
        # payouts table: cron_file /etc/cron.d/novapay-payouts AND /etc/cron.d/payouts-old for every date
        with risk("R1: pays merchants TWICE\n2 cron files at 18:00, every date since Dec 3"):
            # describe-instances: 1 AZ, DeleteOnTermination true; describe-snapshots 0;
            # disableApiTermination false; DiskUsedPercent 93-94%
            with risk("R2: single old server, 1 AZ, no snapshot\ndisk 93% full: debug log never rotated"):
                # the only payout trigger: 3 schedules, 0 rules in the account, none call payouts (2026-12-15)
                with Cluster("SINGLE POINT OF FAILURE\nif it dies, nobody is paid\nand nobody is told",
                             graph_attr={"pencolor": RED, "penwidth": "5", "fontcolor": RED, "fontsize": "15",
                                         "bgcolor": "#ffc9c9", "style": "rounded,bold"}):
                    # tag project=novapay, not in stack, managed-by=hand: ec2 describe-instances
                    # i-01bcd447d63a18c49 (stack output LegacyServer only points at it)
                    legacy = EC2("old payouts server\nnovapay-payouts-legacy\nt4g.micro, 1 AZ\n"
                                 "termination protection OFF", fontcolor=RED, nodeid="legacy")
                # tag project=novapay, not in stack, managed-by=hand: ec2 describe-volumes vol-02fd3f74950cdbfff
                # (gp3, 8 GB, Encrypted false)
                disk = EBS("8 GB disk\nno snapshot, not encrypted\n(deleted with the server)", nodeid="disk")
        # security review: admin page on port 8081 of the legacy server (not an AWS resource; runs on the server)
        with risk("R8: admin page can redirect payouts\nhard-coded 'admin' login"):
            admin = Client("old admin page :8081\n'Change payout account' form", nodeid="admin")
        # security review + reliability.md: secrets in plain text in user data (names only here; NOT re-read)
        with risk("R9: secrets in plain text\nin EC2 user data"):
            userdata = GenericSamlToken("startup script (user data)\nLEGACY_TOKEN + admin password",
                                        nodeid="userdata")
        # tag project=novapay, not in stack, managed-by=hand: ec2 describe-security-groups
        # sg-03582cdf7ba255b05 novapay-legacy-sg: 22 and 8081 from 0.0.0.0/0
        with risk("R3: SSH 22 + admin 8081 open to internet\nroot login allowed"):
            sg = GenericFirewall("firewall\nnovapay-legacy-sg\nopen to 0.0.0.0/0", nodeid="sg")
        # not in stack, no tags (managed-by: none): ssm describe-parameters /novapay/legacy/heartbeat,
        # LastModifiedUser = assumed-role NovaPayStackRole-legacy/i-01bcd447d63a18c49 (value not read)
        heartbeat = SystemsManagerParameterStore("heartbeat\nSSM /novapay/legacy/heartbeat\n(written by the server)",
                                                 nodeid="heartbeat")

    # cloudtrail describe-trails: []; ec2 describe-flow-logs: []
    with risk("R10: a break-in would go unnoticed\nno CloudTrail trail, no VPC flow logs"):
        # other command: cloudtrail describe-trails returned 0 trails (a box for something MISSING)
        audit = Cloudtrail("audit logs: NONE\n(0 trails, 0 flow logs)", nodeid="audit")

    # cloudwatch describe-alarms: 8 alarms, only idle-stop has an action (EC2 stop); all notBreaching
    with risk("R6: nobody is told when something breaks\nno alarm notifies; missing data = OK"):
        # stack novapay: LogicalIds LegacyCpuHigh, LegacyDiskHigh, LegacyIdleStop, LegacyStatusCheck,
        # ThrottlePaymentsTable, ThrottleLedgerTable, ThrottleRefundsTable, ThrottlePayoutsTable (AWS::CloudWatch::Alarm)
        alarms = Cloudwatch("8 alarms\n(none send a message,\nnone on the API)", nodeid="alarms")

    with plain("Status page and practice traffic"):
        # stack novapay: LogicalId StatusSchedule (AWS::Scheduler::Schedule) novapay-status-checks, rate(5 minutes)
        status_sched = EventbridgeScheduler("every 5 min\nnovapay-status-checks", nodeid="status_sched")
        # stack novapay: LogicalId StatusFunction (AWS::Lambda::Function) novapay-status; output StatusPage
        status_fn = Lambda("status checker\nnovapay-status", nodeid="status")
        # stack novapay: LogicalId TrafficRobot (AWS::Scheduler::Schedule) novapay-traffic-robot,
        # rate(20 minutes) -> Lambda novapay-api
        robot = EventbridgeScheduler("practice buyers\nnovapay-traffic-robot\nevery 20 min", nodeid="robot")

    with Cluster("The novapay tool's own (not the product)",
                 graph_attr={"bgcolor": "#f2f2f2", "pencolor": GREY, "fontcolor": "#666666"}):
        # stack novapay: LogicalIds PlatformFunction (AWS::Lambda::Function) novapay-platform and
        # Platform (Custom::NovaPayPlatform)
        platform = Lambda("novapay-platform\n(tool's function)", nodeid="platform")
        # not in stack, no tags (managed-by: none): ssm describe-parameters /novapay/module,
        # LastModifiedUser = assumed-role NovaPayStackRole-platform/novapay-platform (value not read)
        module_param = SystemsManagerParameterStore("bootcamp module\nSSM /novapay/module", nodeid="module_param")

    with Cluster("Platform & identity (plumbing, all from the stack unless marked)",
                 graph_attr={"bgcolor": "#f7f7fb", "pencolor": "#8888aa", "style": "rounded"}):
        with plain("Network", bg="#eef0f8"):
            # stack novapay: LogicalId Vpc (AWS::EC2::VPC) vpc-0fbf998a89e5e7e3a novapay-vpc 10.42.0.0/16
            vpc = VPC("network\nnovapay-vpc\n10.42.0.0/16", nodeid="vpc")
            # stack novapay: LogicalIds SubnetA subnet-088f823c6ae32ea4d (us-east-1a), SubnetB
            # subnet-0da3b577311953173 (us-east-1b), SubnetARoute, SubnetBRoute; ec2 describe-subnets:
            # MapPublicIpOnLaunch true
            subnets = PublicSubnet("2 public subnets\nA us-east-1a (server is here)\nB us-east-1b (empty)",
                                   nodeid="subnets")
            # stack novapay: LogicalIds Igw (AWS::EC2::InternetGateway) igw-0f6b99bfe6ba15a33, IgwAttach,
            # RouteTable rtb-0c5c2a415d22f173d, DefaultRoute (0.0.0.0/0 -> igw)
            igw = InternetGateway("internet gateway\n+ route table\n(0.0.0.0/0 -> internet)", nodeid="igw")
        with plain("Identity and keys", bg="#eef0f8"):
            # stack novapay: LogicalId LegacyProfile (AWS::IAM::InstanceProfile) NovaPayStackProfile-legacy and
            # LegacyRole (AWS::IAM::Role) NovaPayStackRole-legacy; ec2 describe-instances IamInstanceProfile
            profile = IdentityAndAccessManagementIamRole("server's identity\nprofile NovaPayStackProfile-legacy\n"
                                                         "role NovaPayStackRole-legacy", nodeid="profile")
            # stack novapay: LogicalIds ApiRole, SchedulerRole, BudgetActionRole, PlatformRole (AWS::IAM::Role);
            # lambda list-functions: novapay-api AND novapay-status use NovaPayStackRole-api;
            # scheduler get-schedule: all 3 schedules use NovaPayStackRole-scheduler
            roles = IdentityAndAccessManagementIamRole("4 more roles\nNovaPayStackRole-api / -scheduler\n"
                                                       "-budget / -platform", nodeid="roles")
            # stack novapay: LogicalIds AgentUser (AWS::IAM::User) novapay-agent and AgentKey (AWS::IAM::AccessKey);
            # stack output AgentUser (ARN). Key id and secret are NOT shown.
            agent = User("AI agent's identity\nIAM user novapay-agent\n(1 access key)", nodeid="agent")
            # stack novapay: LogicalIds NovaPayAgentPolicy, NovaPayBoundary (AWS::IAM::ManagedPolicy)
            policies = IdentityAndAccessManagementIamPermissions("what the agent may do\npolicy NovaPayAgent\n"
                                                                 "+ boundary NovaPayBoundary", nodeid="policies")
            # stack novapay: LogicalId AgentKeySecret (AWS::SecretsManager::Secret) novapay-agent-key
            # (tag managed-by=platform); secretsmanager describe-secret: KmsKeyId none, rotation off. Value NOT read.
            secret = SecretsManager("agent key, stored\nSecrets Manager\nnovapay-agent-key", nodeid="secret")
            # other commands, no KMS resource in stack or tags: secretsmanager describe-secret KmsKeyId none
            # (AWS-managed aws/secretsmanager), dynamodb describe-table SSEDescription null (AWS-owned key),
            # s3api get-bucket-encryption AES256 (SSE-S3), ec2 describe-volumes Encrypted false;
            # kms list-keys / list-aliases: AccessDenied for novapay-agent
            kms = KeyManagementService("encryption keys\nAWS-managed only\n(no NovaPay KMS key seen)", nodeid="kms")
        with plain("Money guard", bg="#eef0f8"):
            # stack novapay: LogicalId Budget (AWS::Budgets::Budget) novapay-budget; budgets describe-budget:
            # 50.0 USD MONTHLY; stack output Budget
            budget = Budgets("budget novapay-budget\n$50 a month", nodeid="budget")
            # stack novapay: LogicalIds HardStopAgent + HardStopLegacy (AWS::Budgets::BudgetsAction), BudgetActionRole;
            # budgets describe-budget-actions-for-budget: at 100%: AWSDenyAll on novapay-agent, STOP_EC2 legacy
            hardstop = Budgets("hard stop at $50\n(2 automatic actions)", nodeid="hardstop")

    # ---- one payment, left to right ----
    phone >> Edge(label="1. opens /pay") >> cdn
    cdn >> Edge(style="dashed", label="every page request") >> rewrite
    cdn >> Edge(label="2. pages") >> web
    cdn >> Edge(label="3. /api/*") >> api
    api >> Edge(label="4. runs") >> app
    app >> Edge(label="5. saves") >> payments
    app >> ledger
    app >> refunds
    app >> Edge(label="6. writes receipt") >> receipts
    app >> Edge(style="dashed", label="publishes") >> bus

    # ---- the evening payouts ----
    wake >> Edge(label="starts") >> legacy
    legacy - disk
    sg - legacy
    sg - Edge(color=RED, label="8081") - admin
    admin - Edge(style="dashed", label="runs on", headport="w") - legacy
    userdata >> Edge(style="dashed", label="boots") >> legacy
    legacy >> Edge(color=RED, penwidth="2", tailport="e", label="18:00 x2: payouts\n(token LEGACY_TOKEN)") >> api
    app >> Edge(label="payout rows") >> payouts_tbl
    legacy >> Edge(style="dashed", color=RED, label="never copied: backup script\ntargets novapay-backups-old\n(does not exist)") >> backups
    legacy >> Edge(style="dashed", label="writes") >> heartbeat

    # ---- watching ----
    alarms >> Edge(style="dotted") >> legacy
    alarms >> Edge(style="dotted") >> payments
    audit >> Edge(style="dotted", color=RED, label="nothing recorded") >> sg
    status_sched >> Edge(style="dotted", label="runs") >> status_fn
    status_fn >> Edge(style="dotted", label="checks") >> app
    robot >> Edge(style="dotted", label="fake coffees") >> app
    platform >> Edge(style="dotted", color=GREY) >> web
    platform >> Edge(style="dotted", color=GREY, label="writes") >> module_param
    app >> Edge(style="dotted", label="logs") >> logs
    status_fn >> Edge(style="dotted") >> logs

    # ---- platform & identity ----
    legacy >> Edge(style="dotted", label="lives in subnet A") >> subnets
    vpc - Edge(style="dotted") - subnets
    subnets - Edge(style="dotted") - igw
    legacy >> Edge(style="dotted", label="runs as") >> profile
    app >> Edge(style="dotted", label="runs as") >> roles
    secret >> Edge(style="dotted", label="holds its key") >> agent
    agent >> Edge(style="dotted", label="limited by") >> policies
    secret >> Edge(style="dotted", label="encrypted by") >> kms
    budget >> Edge(label="at $50") >> hardstop
    hardstop >> Edge(label="deny all") >> agent
    hardstop >> Edge(label="stop server", color="#555555") >> legacy

    with Cluster("Legend", graph_attr={"bgcolor": "white", "pencolor": "#333333"}):
        # not an AWS resource: the key to the picture
        Node("Red frame = risk (R1..R13)\nRed arrow = money or access moving wrongly\n"
             "Solid arrow = a call in the payment flow\nDotted = watching / practice / tool / plumbing\n"
             "Not in the stack: server, disk, firewall (managed-by=hand)\n"
             "and 2 SSM parameters (no tags)",
             shape="note", fontsize="12", width="5.2", height="1.7", fixedsize="true", labelloc="c",
             nodeid="legend")

    layout = json.loads(diagram.dot.pipe(format="json", quiet=True))


# ---------------------------------------------------------------------------------------------------------------
# The editable copy: novapay.drawio, built from the Graphviz layout above, so it can never drift from the PNG.
# ---------------------------------------------------------------------------------------------------------------
ICONS = {  # node id -> (draw.io aws4 icon, colour)
    "phone": ("mobile_client", "#232F3E"), "cdn": ("cloudfront", "#8C4FFF"), "api": ("api_gateway", "#8C4FFF"),
    "rewrite": ("cloudfront_functions", "#8C4FFF"), "web": ("s3", "#7AA116"), "app": ("lambda", "#ED7100"),
    "bus": ("eventbridge", "#E7157B"), "logs": ("cloudwatch_2", "#E7157B"), "payments": ("dynamodb", "#C925D1"),
    "refunds": ("dynamodb", "#C925D1"), "ledger": ("dynamodb", "#C925D1"), "payouts": ("dynamodb", "#C925D1"),
    "backups": ("s3", "#7AA116"), "receipts": ("s3", "#7AA116"), "wake": ("eventbridge", "#E7157B"),
    "legacy": ("ec2", "#ED7100"), "disk": ("elastic_block_store", "#7AA116"), "admin": ("client", "#232F3E"),
    "userdata": ("saml_token", "#232F3E"), "sg": ("generic_firewall", "#232F3E"),
    "heartbeat": ("systems_manager", "#E7157B"), "audit": ("cloudtrail", "#E7157B"),
    "alarms": ("cloudwatch_2", "#E7157B"), "status_sched": ("eventbridge", "#E7157B"),
    "status": ("lambda", "#ED7100"), "robot": ("eventbridge", "#E7157B"), "platform": ("lambda", "#999999"),
    "module_param": ("systems_manager", "#999999"), "vpc": ("vpc", "#8C4FFF"), "subnets": ("vpc", "#8C4FFF"),
    "igw": ("internet_gateway", "#8C4FFF"), "profile": ("role", "#DD344C"), "roles": ("role", "#DD344C"),
    "agent": ("user", "#232F3E"), "policies": ("permissions", "#DD344C"), "secret": ("secrets_manager", "#DD344C"),
    "kms": ("key_management_service", "#DD344C"), "budget": ("budgets", "#7AA116"),
    "hardstop": ("budgets", "#7AA116"),
}


def write_drawio(layout, path):
    x0, y0, x1, y1 = (float(v) for v in layout["bb"].split(","))
    flip = lambda y: y1 - y  # Graphviz y grows upwards, draw.io y grows downwards
    html = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")

    mxfile = ET.Element("mxfile", host="diagram.py")
    model = ET.SubElement(ET.SubElement(mxfile, "diagram", id="novapay", name="NovaPay"), "mxGraphModel",
                          dx="1400", dy="1000", grid="1", gridSize="10", page="0")
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    ids = {"0", "1"}

    def cell(cid, value, style, geo, **kw):
        assert cid not in ids, f"duplicate draw.io id {cid}"
        ids.add(cid)
        c = ET.SubElement(root, "mxCell", id=cid, value=value, style=style, parent="1", **kw)
        g = ET.SubElement(c, "mxGeometry", **{k: str(round(v)) for k, v in geo.items()})
        g.set("as", "geometry")
        return c

    cell("title", html(layout.get("label", "")), "text;html=1;fontSize=16;fontStyle=1;",
         {"x": 0, "y": -40, "width": x1 - x0, "height": 30}, vertex="1")

    objects = layout.get("objects", [])
    clusters = [o for o in objects if o.get("name", "").startswith("cluster")]
    nodes = [o for o in objects if not o.get("name", "").startswith("cluster")]

    # frames: biggest first, so inner frames are drawn on top
    def area(o):
        a, b, c, d = (float(v) for v in o["bb"].split(","))
        return (c - a) * (d - b)

    for i, cl in enumerate(sorted(clusters, key=area, reverse=True)):
        a, b, c, d = (float(v) for v in cl["bb"].split(","))
        pen, bg = cl.get("pencolor", "#9bb"), cl.get("bgcolor", "#e5f2fb")
        width = cl.get("penwidth", "1")
        style = (f"rounded=1;whiteSpace=wrap;html=1;fillColor={bg};strokeColor={pen};strokeWidth={width};"
                 f"fontColor={cl.get('fontcolor', '#333333')};verticalAlign=top;align=left;spacingLeft=6;fontSize=12;")
        if width == "5":
            style += "fontStyle=1;"
        cell(f"f{i}", html(cl.get("label", "")), style,
             {"x": a - x0, "y": flip(d), "width": c - a, "height": d - b}, vertex="1")

    gvid_to_id = {}
    for n in nodes:
        gvid_to_id[n["_gvid"]] = n["name"]
        cx, cy = (float(v) for v in n["pos"].split(","))
        w, h = float(n["width"]) * 72, float(n["height"]) * 72
        if n["name"] == "legend":
            cell("legend", html("Legend\n" + n.get("label", "")),
                 "shape=note;whiteSpace=wrap;html=1;align=left;spacingLeft=6;fontSize=11;",
                 {"x": cx - w / 2 - x0, "y": flip(cy) - h / 2, "width": w, "height": h}, vertex="1")
            continue
        icon, colour = ICONS[n["name"]]
        font = RED if n.get("fontcolor") == RED else "#232F3E"
        style = (f"sketch=0;outlineConnect=0;fontColor={font};gradientColor=none;fillColor={colour};"
                 "strokeColor=#ffffff;dashed=0;verticalLabelPosition=bottom;verticalAlign=top;align=center;"
                 f"html=1;fontSize=11;aspect=fixed;shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{icon};")
        if font == RED:
            style += "fontStyle=1;"
        cell(n["name"], html(n.get("label", "")), style,
             {"x": cx - 30 - x0, "y": flip(cy) - h / 2 + 10, "width": 60, "height": 60}, vertex="1")

    for i, e in enumerate(layout.get("edges", []), start=1):
        src, dst = gvid_to_id[e["tail"]], gvid_to_id[e["head"]]
        assert src in ids and dst in ids, f"edge e{i} points to a missing box"
        style = "html=1;fontSize=10;curved=1;rounded=1;"
        style += "endArrow=none;" if e.get("dir") == "none" else "endArrow=block;"
        if e.get("style") == "dashed":
            style += "dashed=1;"
        elif e.get("style") == "dotted":
            style += "dashed=1;dashPattern=1 3;"
        if e.get("color"):
            style += f"strokeColor={e['color']};fontColor={e['color']};"
        if e.get("penwidth"):
            style += f"strokeWidth={e['penwidth']};"
        c = cell(f"e{i}", html(e.get("label", "")), style, {"relative": 1}, edge="1", source=src, target=dst)

    ET.indent(mxfile)
    ET.ElementTree(mxfile).write(path, encoding="utf-8", xml_declaration=False)


write_drawio(layout, os.path.join(HERE, "novapay.drawio"))
