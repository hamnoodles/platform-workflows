"""The dashboard icon's facts step of .github/workflows/app.yml (admin repository:
specs/038-dashboard-tiles contracts/policy-input.md): the inline reader, run as written in the
workflow, gives the same facts as the platform for every sample (expected.json is the platform's)."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
SAMPLES = REPO / "tests/fixtures/dashboard-icons"
EXPECTED = json.loads((SAMPLES / "expected.json").read_text())
STEPS = yaml.safe_load((REPO / ".github/workflows/app.yml").read_text())["jobs"]["build"]["steps"]
(FACTS_STEP,) = [s for s in STEPS if s.get("name") == "Dashboard icon facts"]
READER = re.search(r"<<'PY'\n(.*?)\nPY\n", FACTS_STEP["run"], re.S).group(1)


def run_reader(tmp_path, manifest, files=()):
    repo = tmp_path / "repo"
    repo.mkdir()
    for name, target in files:
        (repo / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SAMPLES / name, repo / target)
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    out = tmp_path / "dashboard-icon.json"
    subprocess.run([sys.executable, "-I", "-c", READER, str(tmp_path / "manifest.json"), str(out)],
                   cwd=repo, check=True, capture_output=True)
    return json.loads(out.read_text()) if out.exists() else None


def manifest(icon):
    return [{"name": "myapp", "dashboard": {"icon": icon}}]


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_samples_give_the_platforms_facts(tmp_path, name):
    facts = run_reader(tmp_path, manifest("deploy/" + name), [(name, "deploy/" + name)])
    assert facts == {"kind": "dashboard-icon", "path": "deploy/" + name, "exists": True, **EXPECTED[name]}


@pytest.mark.parametrize("icon", ["../tile.png", "/etc/hostname", "deploy\\tile.png", "a/../../tile.png"])
def test_paths_outside_the_repository_are_not_read(tmp_path, icon):
    facts = run_reader(tmp_path, manifest(icon), [("ok-256.png", "tile.png")])
    assert facts["exists"] is False and facts["bytes"] is None


def test_a_link_out_of_the_repository_is_not_read(tmp_path):
    (tmp_path / "outside.png").write_bytes((SAMPLES / "ok-256.png").read_bytes())
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "tile.png").symlink_to(tmp_path / "outside.png")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest("tile.png")))
    out = tmp_path / "facts.json"
    subprocess.run([sys.executable, "-I", "-c", READER, str(tmp_path / "manifest.json"), str(out)], cwd=repo, check=True)
    assert json.loads(out.read_text())["exists"] is False


def test_missing_icon(tmp_path):
    assert run_reader(tmp_path, manifest("deploy/tile.png")) == {
        "kind": "dashboard-icon", "path": "deploy/tile.png", "exists": False,
        "bytes": None, "format": None, "width": None, "height": None}


@pytest.mark.parametrize("doc", [[{"name": "myapp"}], [{"name": "myapp", "dashboard": {"title": "x"}}],
                                 [None, {"name": "myapp"}], "not json", [{"a": 1}, {"b": 2}]])
def test_no_icon_no_facts(tmp_path, doc):
    if doc == "not json":
        (tmp_path / "repo").mkdir()
        (tmp_path / "manifest.json").write_text("{")
        out = tmp_path / "facts.json"
        subprocess.run([sys.executable, "-I", "-c", READER, str(tmp_path / "manifest.json"), str(out)],
                       cwd=tmp_path / "repo", check=True)
        assert not out.exists()
        return
    assert run_reader(tmp_path, doc) is None


def test_reader_is_standard_library_only():
    imports = re.findall(r"^import (.+)$", READER, re.M)
    assert imports == ["json, os, sys"] and "from " not in READER


def test_the_policy_step_passes_the_facts():
    (validate,) = [s for s in STEPS if s.get("name") == "Validate platform.yaml and deploy/compose.yaml"]
    run = validate["run"]
    assert '"$RUNNER_TEMP/facts:/facts:ro"' in run and '"${facts[@]}"' in run
    assert "facts=(/facts/dashboard-icon.json)" in run
    assert STEPS.index(FACTS_STEP) == STEPS.index(validate) - 1
