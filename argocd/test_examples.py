"""Static checks for the bundled deployment examples. No CLI or cluster access."""

import json
import re
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHART = ROOT / "helm/aurora-nav"


def read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class DeploymentExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = read_yaml(HERE / "project.yaml")
        cls.apps = list(yaml.safe_load_all((HERE / "application.yaml").read_text(encoding="utf-8")))
        cls.defaults = read_yaml(CHART / "values.yaml")

    def test_isolated_project_and_manual_sync(self):
        project = self.project["spec"]
        self.assertEqual(project["sourceRepos"], ["https://github.com/alovladi007/AURORA-NAV.git"])
        self.assertEqual(project["clusterResourceWhitelist"], [])
        self.assertEqual(project["clusterResourceBlacklist"], [{"group": "*", "kind": "*"}])
        allowed = {item["kind"] for item in project["namespaceResourceWhitelist"]}
        self.assertEqual(
            allowed,
            {
                "Service",
                "Deployment",
                "Job",
                "Ingress",
                "HorizontalPodAutoscaler",
                "PodDisruptionBudget",
            },
        )
        self.assertEqual(len(self.apps), 3)
        self.assertEqual(len({a["spec"]["destination"]["namespace"] for a in self.apps}), 3)
        self.assertCountEqual(
            project["destinations"], [app["spec"]["destination"] for app in self.apps]
        )
        for app in self.apps:
            spec = app["spec"]
            self.assertNotIn("finalizers", app["metadata"])
            self.assertEqual(spec["project"], self.project["metadata"]["name"])
            self.assertIn(spec["source"]["repoURL"], project["sourceRepos"])
            self.assertEqual(spec["destination"]["server"], "https://kubernetes.default.svc")
            self.assertTrue(spec["destination"]["namespace"].startswith("geoantilles-"))
            self.assertNotIn("automated", spec["syncPolicy"])
            options = set(spec["syncPolicy"]["syncOptions"])
            self.assertIn("FailOnSharedResource=true", options)
            self.assertLessEqual(
                options, {"FailOnSharedResource=true", "RespectIgnoreDifferences=true"}
            )

    def test_templates_need_reviewed_pins_and_external_resources(self):
        schema = json.loads((CHART / "values.schema.json").read_text(encoding="utf-8"))
        pattern = schema["definitions"]["image"]["properties"]["digest"]["pattern"]
        for app in self.apps:
            source = app["spec"]["source"]
            release = app["metadata"]["name"]
            self.assertEqual(ROOT / source["path"], CHART)
            self.assertEqual(source["targetRevision"], "REPLACE_WITH_REVIEWED_COMMIT_SHA")
            self.assertEqual(source["helm"]["releaseName"], release)
            values = yaml.safe_load(source["helm"]["values"])
            self.assertEqual(values["credentials"], {"existingSecret": release + "-credentials"})
            self.assertEqual(values["storage"], {"existingClaim": release + "-uploads"})
            self.assertEqual(values["global"]["imagePullPolicy"], "IfNotPresent")
            for component in ("backend", "frontend"):
                image = values[component]["image"]
                self.assertEqual(
                    image["repository"], self.defaults[component]["image"]["repository"]
                )
                self.assertIn("REPLACE_WITH_", image["digest"])
                self.assertIsNone(re.fullmatch(pattern, image["digest"]))

    def test_only_autoscaled_deployments_ignore_replicas(self):
        for app in self.apps:
            spec = app["spec"]
            helm = spec["source"]["helm"]
            preset = read_yaml(CHART / helm["valueFiles"][0])
            self.assertEqual(helm["releaseName"], "geoantilles-" + preset["global"]["environment"])
            expected = set()
            for component in ("backend", "frontend"):
                if preset.get(component, {}).get("autoscaling", {}).get("enabled"):
                    expected.add(helm["releaseName"] + "-" + self.defaults[component]["name"])
            exceptions = spec.get("ignoreDifferences", [])
            self.assertEqual({entry["name"] for entry in exceptions}, expected)
            for entry in exceptions:
                self.assertEqual(entry["group"], "apps")
                self.assertEqual(entry["kind"], "Deployment")
                self.assertEqual(entry["jsonPointers"], ["/spec/replicas"])

    def test_helper_is_preview_first_and_builds_two_images(self):
        helper = (ROOT / "k8s-deploy.sh").read_text(encoding="utf-8")
        self.assertIn("mode=--render", helper)
        self.assertIn("KUBECONFIG=/dev/null helm template", helper)
        preview, install = helper.split("require_tool kubectl")
        self.assertIn("render_chart\n    exit 0", preview)
        self.assertNotIn("helm install", preview)
        self.assertIn('helm install "$release" "$chart" --kube-context "$context"', install)
        self.assertEqual(install.count("docker build "), 2)
        self.assertIn("NEXT_PUBLIC_API_URL=$api_origin", install)
        for component in ("backend", "frontend"):
            self.assertIn(f'"$script_dir/{component}"', install)
            self.assertIn(f"{component}.image.digest=", helper)
        for stale in (
            "helm upgrade",
            "helm dependency",
            "kind delete",
            "create secret",
            "services/",
            "docker.sock",
            "istioctl",
            ":1.0.0",
        ):
            self.assertNotIn(stale, helper)


if __name__ == "__main__":
    unittest.main()
