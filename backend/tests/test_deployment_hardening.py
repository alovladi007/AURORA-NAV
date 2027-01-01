"""Offline checks. Never invoke a release, restore, container, or cloud CLI."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KUBE = ROOT / "scripts/deploy-production.sh"
GCP = ROOT / "deploy/gcp/deploy.sh"
RESTORE = ROOT / "scripts/restore-database.sh"
pytestmark = pytest.mark.skipif(not (ROOT / "k8s").is_dir(), reason="requires the repository tree")


@pytest.mark.parametrize("script", [KUBE, GCP, RESTORE])
def test_script_guards(script: Path) -> None:
    contents = script.read_text()
    assert "set -euo pipefail" in contents
    assert "set +x" in contents and "umask 077" in contents
    assert "|| true" not in contents
    if shutil.which("bash"):
        subprocess.run(["bash", "-n", str(script)], check=True)


def test_release_gates() -> None:
    kube, gcp = KUBE.read_text(), GCP.read_text()
    for release in [kube, gcp]:
        assert "app.db.seed" not in release
        assert release.count("alembic upgrade head") == 1
        assert "WHERE is_active AND lower(email)" in release
        assert "NEXT_PUBLIC_API_URL" in release
        assert "--password " not in release
    assert "--from-literal" not in kube
    assert "postgres-storage-aurora-postgres-0" in kube and "--from-file=" in kube
    assert kube.index("--for=condition=complete") < kube.index(
        'cluster apply -f "$PRIVATE_DIR/workloads.yaml"'
    )
    assert "sql users set-password" not in gcp and "versions add" not in gcp
    assert "--flags-file=" in gcp
    assert gcp.index("Project confirmation missing") < gcp.index("gcloud services enable")
    assert gcp.index("--wait") < gcp.index("gcloud run deploy aurora-backend")
    command = gcp.split("<<'SH'\n", 1)[1].split("\nSH\n", 1)[0]
    assert "|" not in command  # reserved as the gcloud --args delimiter
    if shutil.which("sh"):
        subprocess.run(["sh", "-n"], input=command, text=True, check=True)


@pytest.mark.parametrize(
    ("url", "mode", "ok"),
    [
        ("rediss://broker.invalid:6379", "new", True),
        ("rediss://broker.invalid:6379?ssl_cert_reqs=required", "existing", True),
        ("rediss://broker.invalid:6379", "existing", False),
        ("redis://broker.invalid", "new", False),
        ("rediss://broker.invalid:bad", "new", False),
        ("rediss://broker.invalid?ssl_cert_reqs=none", "new", False),
    ],
)
def test_redis_validation(url: str, mode: str, ok: bool) -> None:
    # Run only the isolated URL parser on synthetic values.
    validation = GCP.read_text().split("python3 -c '\n", 1)[1].split('\n\' "$1"', 1)[0]
    result = subprocess.run(
        [sys.executable, "-c", validation, mode], input=url, text=True, capture_output=True
    )
    assert (result.returncode == 0) == ok
    assert url not in result.stderr
    assert result.stdout == (url + "?ssl_cert_reqs=required" if ok and mode == "new" else "")


def test_restore_checks_before_database_access() -> None:
    restore = RESTORE.read_text()
    target = restore.index('case "$TARGET"')
    for check in (
        "sha256sum",
        "gzip -dc",
        "PostgreSQL database dump complete",
        "public.alembic_version",
    ):
        assert restore.index(check) < target
    assert "restore aurora_nav" in restore
    assert "psql -X -w --single-transaction --set=ON_ERROR_STOP=1" in restore
