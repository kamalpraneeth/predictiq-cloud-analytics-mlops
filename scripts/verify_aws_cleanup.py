"""Verify Zero Orphaned PredictIQ AWS Resources After Terraform Destroy (Phase 18).

Checks EC2, EBS volumes, EBS snapshots, Elastic IPs, RDS, S3, ECR, Lambda,
CloudWatch Log Groups/Alarms, SSM Parameter Store, Budgets, and IAM access keys
without touching unrelated existing resources (such as default VPC or AWS Glue).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import boto3


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify complete Phase 18 AWS cleanup")
    parser.add_argument("--profile", default=os.environ.get("AWS_PROFILE", "predictiq-login"))
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    parser.add_argument("--output", default=str(Path(__file__).resolve().parents[1] / "docs" / "aws_cleanup_verification.json"))
    args = parser.parse_args()

    aws_bin = shutil.which("aws") or str(
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Programs"
        / "Amazon"
        / "AWSCLIV2"
        / "Amazon"
        / "AWSCLIV2"
        / "aws.exe"
    )

    # Support both standard profiles and `aws login` profiles via export-credentials
    raw = subprocess.check_output(  # nosec B603
        [aws_bin, "configure", "export-credentials", "--profile", args.profile, "--format", "process"],
        text=True,
    )
    creds = json.loads(raw)
    sess = boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds.get("SessionToken"),
        region_name=args.region,
    )

    sts = sess.client("sts")
    acct = sts.get_caller_identity()["Account"]
    masked_acct = "****" + acct[-4:]

    ec2 = sess.client("ec2")
    rds = sess.client("rds")
    s3 = sess.client("s3")
    ecr = sess.client("ecr")
    lam = sess.client("lambda")
    logs = sess.client("logs")
    cw = sess.client("cloudwatch")
    ssm = sess.client("ssm")
    iam = sess.client("iam")
    budgets = sess.client("budgets")

    active_ec2 = [
        i["InstanceId"]
        for r in ec2.describe_instances(
            Filters=[
                {"Name": "tag:Project", "Values": ["predictiq"]},
                {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]},
            ]
        )["Reservations"]
        for i in r["Instances"]
    ]
    predictiq_vpcs = [
        v["VpcId"]
        for v in ec2.describe_vpcs(Filters=[{"Name": "tag:Project", "Values": ["predictiq"]}])["Vpcs"]
    ]
    default_vpcs = [
        v["VpcId"]
        for v in ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])["Vpcs"]
    ]
    ebs_volumes = [
        v["VolumeId"]
        for v in ec2.describe_volumes(Filters=[{"Name": "tag:Project", "Values": ["predictiq"]}])["Volumes"]
    ]
    snapshots = [
        s["SnapshotId"]
        for s in ec2.describe_snapshots(OwnerIds=["self"])["Snapshots"]
    ]
    eips = [a.get("PublicIp") for a in ec2.describe_addresses()["Addresses"]]
    rds_dbs = [
        d["DBInstanceIdentifier"]
        for d in rds.describe_db_instances()["DBInstances"]
        if d["DBInstanceIdentifier"].startswith("predictiq-")
    ]
    s3_buckets = [
        b["Name"]
        for b in s3.list_buckets()["Buckets"]
        if b["Name"].startswith("predictiq-")
    ]
    ecr_repos = [
        r["repositoryName"]
        for r in ecr.describe_repositories()["repositories"]
        if r["repositoryName"].startswith("predictiq-")
    ]
    lambda_fns = [
        f["FunctionName"]
        for f in lam.list_functions()["Functions"]
        if f["FunctionName"].startswith("predictiq-")
    ]
    cw_groups = [
        g["logGroupName"]
        for g in logs.describe_log_groups()["logGroups"]
        if "predictiq" in g["logGroupName"].lower()
    ]
    cw_alarms = [
        a["AlarmName"]
        for a in cw.describe_alarms(AlarmNamePrefix="predictiq-")["MetricAlarms"]
    ]
    ssm_params = [
        p["Name"]
        for p in ssm.get_parameters_by_path(Path="/predictiq", Recursive=True)["Parameters"]
    ]
    predictiq_iam_users = [
        u["UserName"]
        for u in iam.list_users()["Users"]
        if u["UserName"].startswith("predictiq-")
    ]
    predictiq_iam_roles = [
        r["RoleName"]
        for r in iam.list_roles()["Roles"]
        if r["RoleName"].startswith("predictiq-")
    ]
    active_budgets = [
        b["BudgetName"]
        for b in budgets.describe_budgets(AccountId=acct).get("Budgets", [])
        if b["BudgetName"].startswith("predictiq-")
    ]

    ft_raw = subprocess.check_output(  # nosec B603
        [aws_bin, "freetier", "get-account-plan-state", "--profile", args.profile, "--output", "json"],
        text=True,
    )
    ft = json.loads(ft_raw)

    remaining = {
        "active_ec2_instances": active_ec2,
        "predictiq_vpcs": predictiq_vpcs,
        "ebs_volumes": ebs_volumes,
        "ebs_snapshots": snapshots,
        "elastic_ips": eips,
        "rds_instances": rds_dbs,
        "s3_buckets": s3_buckets,
        "ecr_repositories": ecr_repos,
        "lambda_functions": lambda_fns,
        "cloudwatch_log_groups": cw_groups,
        "cloudwatch_alarms": cw_alarms,
        "ssm_parameters": ssm_params,
        "predictiq_iam_users": predictiq_iam_users,
        "predictiq_iam_roles": predictiq_iam_roles,
        "predictiq_budgets": active_budgets,
    }
    zero_orphans = all(len(v) == 0 for v in remaining.values())

    report = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "region": args.region,
        "account_masked": masked_acct,
        "zero_orphaned_predictiq_resources": zero_orphans,
        "remaining_predictiq_resources": remaining,
        "preserved_unrelated_default_vpc_count": len(default_vpcs),
        "post_cleanup_account_plan": {
            "account_plan_type": ft.get("accountPlanType"),
            "account_plan_status": ft.get("accountPlanStatus"),
            "remaining_credits_usd": ft.get("accountPlanRemainingCredits", {}).get("amount"),
            "expiration_date": str(ft.get("accountPlanExpirationDate")),
        },
    }
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if zero_orphans else 1


if __name__ == "__main__":
    raise SystemExit(main())
