"""Read-only checks of the protected synthetic target. Never print provider payloads."""

import asyncio
import json
import os
import re
from urllib.parse import urlparse

import httpx

from mixi.shared.config import validate_deployment_environment
from mixi.shared.db import verify_pool_identity


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("Deployment evidence missing or mismatched")


async def verify(env, client, check_role=verify_pool_identity):
    validate_deployment_environment(env)
    project = env["MIXI_NEON_PROJECT_ID"]
    branch = env["MIXI_EXPECTED_NEON_BRANCH_ID"]
    host = env["MIXI_NEON_ENDPOINT_HOST"]
    endpoint = host.split(".")[0].removesuffix("-pooler")
    require(bool(re.fullmatch("[a-z0-9-]+", project) and re.fullmatch("ep-[a-z0-9-]+", endpoint)))
    require(bool(env["NEON_API_KEY"]))
    response = await client.get(
        f"https://console.neon.tech/api/v2/projects/{project}/endpoints/{endpoint}",
        headers={"Authorization": "Bearer " + env["NEON_API_KEY"]},
    )
    actual = response.raise_for_status().json()["endpoint"]
    require(
        actual["project_id"] == project
        and actual["branch_id"] == branch
        and actual["region_id"] == "aws-us-east-2"
        and actual["id"] == endpoint
        and actual["host"] == host.replace("-pooler.", ".", 1)
    )

    for key, role in (
        ("DATABASE_URL", "mixi_planning_role"),
        ("DATABASE_URL_UNPOOLED", "mixi_planning_role"),
        ("MIXI_PLANNING_DSN", "mixi_planning_role"),
        ("MIXI_ECONOMY_DSN", "mixi_economy_role"),
        ("MIXI_RELAY_DSN", "mixi_outbox_relay_role"),
    ):
        await check_role(env[key], expected_role=role)

    evidence = json.loads(env["MIXI_HOSTED_EVIDENCE"])
    require(
        evidence["commit"] == env["GITHUB_SHA"]
        and evidence["branch"] == branch
        and evidence["project"] == project
        and evidence["function"] == "mixi"
    )
    for key in (
        "synthetic_only",
        "restricted_runtime",
        "streaming",
        "no_disk",
        "no_payload_capture",
        "trigger_headers_stripped",
        "schedule_disabled",
        "retention_reviewed",
    ):
        require(evidence[key] is True)
    origins = env["MIXI_SYNTHETIC_ORIGINS"].split()
    require(bool(origins) and evidence["origins"] == origins)
    for origin in origins:
        parsed = urlparse(origin)
        require(bool(parsed.hostname) and origin == f"https://{parsed.hostname}")
        # Only a synthetic marker. The release gate should reject before ingestion.
        result = await client.post(
            origin + "/api/v1/scans/photo", files={"photo": ("synthetic.jpg", b"synthetic", "image/jpeg")}
        )
        require(result.status_code == 502 and result.json()["code"] == "UPSTREAM_UNAVAILABLE")
        result = await client.post(
            origin + "/_internal/maintenance", headers={"x-neon-trigger-invocation-id": "synthetic"}, json={}
        )
        require(result.status_code == 404 and not result.content)


async def main():
    async with httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False) as client:
        await verify(os.environ, client)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception:
        raise SystemExit("Synthetic deployment verification failed. Promotion blocked.") from None
    print("Synthetic deployment verified.")
