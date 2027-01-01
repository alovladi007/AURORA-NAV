"""Offline manifest checks. Run python3 -B helm/test_chart.py with Helm 3 and PyYAML."""

import os
from pathlib import Path
import re
import subprocess
import unittest

import yaml


CHART = Path(__file__).resolve().parent / "aurora-nav"


def helm(*args, success=True):
    result = subprocess.run(
        ["helm", *args],
        cwd=CHART,
        env={**os.environ, "KUBECONFIG": os.devnull, "HELM_NO_PLUGINS": "1"},
        text=True,
        capture_output=True,
        timeout=30,
    )
    if (result.returncode == 0) != success:
        raise AssertionError(f"Unexpected helm {args!r} result\n{result.stderr}\n{result.stdout[:300]}")
    return result.stdout


def render(*args, release="atlas"):
    manifest = helm("template", release, ".", "--namespace", "ocean", *args)
    objects = {}
    for doc in yaml.safe_load_all(manifest):
        if doc is None:
            continue
        name = doc["metadata"]["name"]
        key = (doc["kind"], name)
        if key in objects or len(name) > 63 or not re.fullmatch(r"[a-z][-a-z0-9]*[a-z0-9]", name):
            raise AssertionError(f"Duplicate or invalid resource {key}")
        if doc["metadata"]["namespace"] != "ocean":
            raise AssertionError(f"Wrong namespace for {key}")
        objects[key] = doc
    return objects


def pod(obj):
    return obj["spec"]["template"]["spec"]


def container(obj):
    return pod(obj)["containers"][0]


def env(obj):
    return {item["name"]: item for item in container(obj)["env"]}


class ChartTest(unittest.TestCase):
    def check_references(self, objects):
        workloads = [
            obj for (kind, _), obj in objects.items() if kind in ("Deployment", "StatefulSet")
        ]
        for workload in workloads:
            self.assertFalse(pod(workload)["automountServiceAccountToken"])
            for volume in pod(workload).get("volumes", []):
                if "configMap" in volume:
                    self.assertIn(("ConfigMap", volume["configMap"]["name"]), objects)
        for (kind, name), obj in objects.items():
            self.assertNotEqual(kind, "Secret")
            if kind == "Service":
                matches = [
                    w for w in workloads
                    if w["spec"]["template"]["metadata"]["labels"] == obj["spec"]["selector"]
                ]
                self.assertEqual(len(matches), 1, name)
                ports = {p["name"] for p in container(matches[0])["ports"]}
                for port in obj["spec"]["ports"]:
                    self.assertIn(port["targetPort"], ports)
            if kind == "HorizontalPodAutoscaler":
                target = obj["spec"]["scaleTargetRef"]
                self.assertNotIn("replicas", objects[target["kind"], target["name"]]["spec"])
            if kind == "PodDisruptionBudget":
                self.assertEqual(obj["spec"]["selector"], objects["Deployment", name]["spec"]["selector"])

    def test_presets(self):
        for file in ("values.yaml", "values-dev.yaml", "values-staging.yaml", "values-production.yaml"):
            with self.subTest(file=file):
                helm("lint", "--strict", ".", "-f", file)
                objects = render("-f", file)
                self.check_references(objects)
                api = objects["Deployment", "atlas-backend-integrated"]
                worker = objects["Deployment", "atlas-worker"]
                web = objects["Deployment", "atlas-frontend"]
                job = objects["Job", "atlas-migration"]
                self.assertEqual(container(api)["livenessProbe"]["httpGet"]["path"], "/live")
                self.assertEqual(container(api)["readinessProbe"]["httpGet"]["path"], "/ready")
                self.assertEqual(container(web)["ports"][0]["containerPort"], 3000)
                self.assertNotIn("SECRET_KEY", env(web))
                self.assertEqual(container(job)["command"], ["alembic", "upgrade", "head"])
                self.assertEqual(job["metadata"]["annotations"]["helm.sh/hook"], "pre-install,pre-upgrade")
                self.assertFalse(pod(job)["automountServiceAccountToken"])
                self.assertNotIn("volumes", pod(job))
                self.assertEqual(container(worker)["command"][0], "celery")
                self.assertIn("atlas-uploads", [name for kind, name in objects if kind == "PersistentVolumeClaim"])
                for obj in (api, worker, job):
                    self.assertEqual(container(obj)["image"], container(api)["image"])
                    self.assertEqual(env(obj)["DEBUG"]["value"], "false")
                    for var, key in (("DATABASE_URL", "database-url"), ("SECRET_KEY", "jwt-secret")):
                        self.assertEqual(
                            env(obj)[var]["valueFrom"]["secretKeyRef"],
                            {"name": "atlas-credentials", "key": key},
                        )
                for obj in (api, worker):
                    self.assertEqual(env(obj)["REDIS_URL"]["valueFrom"]["secretKeyRef"]["key"], "redis-url")
                    self.assertEqual(env(obj)["UPLOAD_DIR"]["value"], container(obj)["volumeMounts"][0]["mountPath"])
                    self.assertEqual(pod(obj)["volumes"][0]["persistentVolumeClaim"]["claimName"], "atlas-uploads")

    def test_existing_resources_and_upgrade_stability(self):
        digest = "sha256:" + "a" * 64
        flags = [
            "--set", "credentials.existingSecret=provisioned,storage.existingClaim=shared",
            "--set", "migrations.databaseKey=ddl-url,global.imagePullSecrets[0].name=registry",
            "--set-string", f"backend.image.digest={digest}",
        ]
        objects = render(*flags)
        self.assertEqual(objects, render(*flags, "--is-upgrade"))
        self.assertNotIn(("PersistentVolumeClaim", "atlas-uploads"), objects)
        for kind, name in (("Job", "atlas-migration"), ("Deployment", "atlas-worker"),
                           ("Deployment", "atlas-backend-integrated")):
            obj = objects[kind, name]
            self.assertEqual(pod(obj)["imagePullSecrets"], [{"name": "registry"}])
            self.assertTrue(container(obj)["image"].endswith("@" + digest))
            self.assertEqual(env(obj)["DATABASE_URL"]["valueFrom"]["secretKeyRef"], {
                "name": "provisioned", "key": "ddl-url" if kind == "Job" else "database-url"
            })
            if kind == "Deployment":
                self.assertEqual(pod(obj)["volumes"][0]["persistentVolumeClaim"]["claimName"], "shared")

    def test_ingress_and_partial_deployments(self):
        options = ["--set", "ingress.enabled=true,backend.service.port=8080,frontend.service.port=8081"]
        objects = render(*options)
        paths = objects["Ingress", "atlas-web"]["spec"]["rules"][0]["http"]["paths"]
        self.assertEqual([path["path"] for path in paths], ["/api", "/"])
        for path in paths:
            ref = path["backend"]["service"]
            self.assertEqual(ref["port"]["number"], objects["Service", ref["name"]]["spec"]["ports"][0]["port"])
        frontend = render(*options, "--set", "backend.enabled=false")
        self.assertEqual(len(frontend), 3)
        self.assertEqual(frontend["Ingress", "atlas-web"]["spec"]["rules"][0]["http"]["paths"], paths[1:])
        api = render(*options, "--set", "frontend.enabled=false,migrations.enabled=false,worker.enabled=false")
        self.assertEqual(len(api), 4)
        self.assertEqual(api["Ingress", "atlas-web"]["spec"]["rules"][0]["http"]["paths"], paths[:1])

    def test_optional_components_and_release_isolation(self):
        enabled = ["timescaledb", "istio", "monitoring", "mlops.feast", "mlops.triton"]
        enabled.extend(f"microservices.{key}" for key in ("auth", "analytics", "navigation", "simulation"))
        flags = ["-f", "values-production.yaml", "--set", ",".join(f"{key}.enabled=true" for key in enabled)]
        helm("lint", "--strict", ".", *flags)
        objects = render(*flags)
        self.check_references(objects)
        self.assertEqual(sum(kind == "Service" for kind, _ in objects), 9)
        for route in objects["VirtualService", "atlas-routes"]["spec"]["http"]:
            self.assertIn(("Service", route["route"][0]["destination"]["host"]), objects)
        other = render(*flags, release="2." + "o" * 50)
        self.check_references(other)
        self.assertTrue(objects.keys().isdisjoint(other.keys()))

    def test_reject_unsafe_or_inconsistent_inputs(self):
        for setting in (
            "backend.env.DATABASE_URL=unused",
            "timescaledb.auth.password=unused",
            "postgresql.enabled=true",
            "backend.name=frontend",
            "worker.concurrency=0",
            "backend.autoscaling.enabled=true,backend.autoscaling.maxReplicas=1",
            "ingress.enabled=true,istio.enabled=true",
        ):
            with self.subTest(setting=setting):
                helm("template", "atlas", ".", "--set", setting, success=False)
        helm("template", "atlas", ".", "--set-string", "migrations.enabled=false", success=False)


if __name__ == "__main__":
    unittest.main()
