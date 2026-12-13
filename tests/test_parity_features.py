"""Reports, guide, update check, MCP resources/prompts, packaging files and the GitHub Action."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import plumbgate
from plumbgate import report, updater
from plumbgate.cli import main
from plumbgate.policy import CaseResult

ROOT = Path(__file__).resolve().parents[1]
TESTS = str(ROOT / "examples" / "support-refunds" / "support-refunds.tests.json")
FAILING = str(ROOT / "examples" / "ci-reports" / "failing.tests.json")


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class ReportTest(unittest.TestCase):
    suites = [("a|b<&>.tests.json", [
        CaseResult("read", {"id": "x|y"}, "allow", "allow", True),
        CaseResult("pay", {"note": "<script>&"}, "allow", "deny", False),
        CaseResult("nuke", None, "deny", "deny", True),
    ])]

    def test_junit_has_one_testcase_per_policy_case_and_one_failure(self):
        root = ET.fromstring(report.to_junit(self.suites).split("\n", 1)[1])
        cases = root.findall("./testsuite/testcase")
        self.assertEqual(len(cases), 3)
        self.assertEqual((root.get("tests"), root.get("failures")), ("3", "1"))
        self.assertEqual(cases[1].find("failure").get("message"), "expected allow, got deny")
        self.assertIsNone(cases[0].find("failure"))
        self.assertTrue(cases[1].get("name").startswith("2: pay "))

    def test_markdown_escapes_pipes_and_html_escapes_markup(self):
        md = report.to_markdown(self.suites)
        self.assertIn("2/3 passed (1 failed)", md)
        self.assertIn('x\\|y', md)
        self.assertNotIn("<script>", report.to_html(self.suites))
        self.assertIn("&lt;script&gt;", report.to_html(self.suites))

    def test_json_round_trips(self):
        data = json.loads(report.to_json(self.suites))
        self.assertEqual((data["passed"], data["total"], data["failures"]), (False, 3, 1))
        self.assertEqual(data["suites"][0]["cases"][2]["params"], None)

    def test_write_one_format_is_a_file_several_a_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            [one] = report.write(["junit"], self.suites, Path(tmp) / "sub" / "j.xml")
            self.assertTrue(one.is_file())
            many = report.write(["md", "html"], self.suites, Path(tmp) / "dir")
            self.assertEqual(sorted(p.name for p in many), ["report.html", "report.md"])


class CliTestFormatsTest(unittest.TestCase):
    def test_several_files_formats_and_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = run_cli("test", TESTS, FAILING, "--format", "junit", "--format", "json", "--out", tmp)
            self.assertEqual(code, 1)
            self.assertIn("8/9 passed", out)
            junit = ET.parse(Path(tmp) / "junit.xml").getroot()
            self.assertEqual(len(junit.findall(".//testcase")), 9)
            self.assertEqual(len(junit.findall(".//failure")), 1)
            self.assertFalse(json.loads((Path(tmp) / "report.json").read_text())["passed"])

    def test_one_format_to_stdout_prints_only_that_format(self):
        code, out, err = run_cli("test", TESTS, "--format", "json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["passed"])
        self.assertIn("[SIMULATION]", err)

    def test_several_formats_need_out(self):
        code, _, err = run_cli("test", TESTS, "--format", "md", "--format", "junit")
        self.assertEqual(code, 2)
        self.assertIn("need --out", err)

    def test_broken_test_file_writes_no_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.tests.json"
            bad.write_text("{", encoding="utf-8")
            code, _, _ = run_cli("test", str(bad), "--format", "junit", "--out", str(Path(tmp) / "j.xml"))
            self.assertEqual(code, 2)
            self.assertFalse((Path(tmp) / "j.xml").exists())


class GuideTest(unittest.TestCase):
    def test_list_and_each_tour(self):
        from plumbgate.guide import TOURS

        code, out, _ = run_cli("guide")
        self.assertEqual(code, 0)
        for key in TOURS:
            self.assertIn(key, out)
            code, out_tour, _ = run_cli("guide", key)
            self.assertEqual(code, 0)
            self.assertIn("1. ", out_tour)
            self.assertIn("press ?", out_tour)

    def test_commands_in_the_guide_parse(self):
        from plumbgate.guide import TOURS
        from test_docs_commands import parses

        for tour in TOURS.values():
            for step in tour.steps:
                if step.command:
                    self.assertIsNone(parses(step.command.replace("...", "--param order_id=A-1001")), step.command)


class UpdaterTest(unittest.TestCase):
    def test_versions(self):
        self.assertTrue(updater.is_newer("v1.10.0", "1.9.9"))
        self.assertFalse(updater.is_newer("1.2.0", "1.2.0"))
        self.assertFalse(updater.is_newer("garbage", "1.2.0"))

    def test_check_messages(self):
        newer = updater.check(lambda: {"tag_name": "v9.0.0", "html_url": "https://github.com/plumbnote/plumbgate/releases/tag/v9.0.0"}, "1.2.0")
        self.assertTrue(newer.update_available)
        self.assertIn("9.0.0 is available", newer.message)
        same = updater.check(lambda: {"tag_name": "v1.2.0"}, "1.2.0")
        self.assertFalse(same.update_available)
        self.assertIn("up to date", same.message)
        self.assertIn("no published release", updater.check(lambda: None, "1.2.0").message)

    def test_request_sends_nothing_but_the_request(self):
        seen = {}

        class Opener:
            def open(self, req, timeout):
                seen.update(url=req.full_url, data=req.data, headers=dict(req.header_items()), method=req.get_method())
                return io.BytesIO(b'{"tag_name": "v1.2.0", "html_url": "https://github.com/plumbnote/plumbgate"}')

        with mock.patch("urllib.request.build_opener", return_value=Opener()):
            self.assertEqual(updater.fetch_latest()["tag_name"], "v1.2.0")
        self.assertEqual(seen["url"], "https://api.github.com/repos/plumbnote/plumbgate/releases/latest")
        self.assertEqual((seen["method"], seen["data"]), ("GET", None))
        self.assertEqual({k.lower() for k in seen["headers"]}, {"accept", "user-agent"})

    def test_redirects_stay_on_the_api_host(self):
        self.assertTrue(updater._https_api("https://api.github.com/x"))
        for url in ("http://api.github.com/x", "https://evil.example/x", "https://u@api.github.com/x"):
            self.assertFalse(updater._https_api(url), url)
        with self.assertRaises(updater.UpdaterError):
            updater._redirect_handler().redirect_request(None, None, 302, "", {}, "https://evil.example/")

    def test_env_var_turns_it_off_and_the_cli_then_makes_no_request(self):
        with mock.patch.dict(os.environ, {updater.ENV_VAR: "1"}), \
                mock.patch.object(updater, "fetch_latest", side_effect=AssertionError("network used")):
            self.assertTrue(updater.disabled_by_env())
            code, out, _ = run_cli("update-check")
        self.assertEqual(code, 0)
        self.assertIn("turned off", out)
        with mock.patch.dict(os.environ, {updater.ENV_VAR: "0"}):
            self.assertFalse(updater.disabled_by_env())

    def test_import_is_cheap(self):
        """The GUI imports the updater at start-up: urllib.request (~0.2 s) loads only for a real check."""
        code = "import sys, plumbgate.updater; sys.exit('urllib.request' in sys.modules)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode, 0)

    def test_cli_reports_errors_with_exit_3(self):
        with mock.patch.dict(os.environ, {updater.ENV_VAR: ""}), \
                mock.patch.object(updater, "fetch_latest", side_effect=updater.UpdaterError("could not reach GitHub")):
            code, _, err = run_cli("update-check")
        self.assertEqual(code, 3)
        self.assertIn("could not reach GitHub", err)


class McpServerParityTest(unittest.TestCase):
    """Over stdio, like a client: a real `python -m plumbgate mcp` process."""

    def test_resources_prompts_instructions_and_get_reference(self):
        msgs = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "resources/list"},
            {"id": 3, "method": "resources/read", "params": {"uri": "plumbgate://schema/policy"}},
            {"id": 4, "method": "resources/read", "params": {"uri": "plumbgate://examples/support-refunds"}},
            {"id": 5, "method": "resources/read", "params": {"uri": "plumbgate://nope"}},
            {"id": 6, "method": "resources/templates/list"},
            {"id": 7, "method": "prompts/list"},
            {"id": 8, "method": "prompts/get", "params": {"name": "write_policy", "arguments": {"agent": "refund bot"}}},
            {"id": 9, "method": "prompts/get", "params": {"name": "write_policy", "arguments": {}}},
            {"id": 10, "method": "tools/list"},
            {"id": 11, "method": "tools/call", "params": {"name": "get_reference", "arguments": {"topic": "writing-policies"}}},
            {"id": 12, "method": "tools/call", "params": {"name": "get_reference", "arguments": {"topic": "example"}}},
            {"id": 13, "method": "resources/read", "params": {"uri": "plumbgate://docs/skill"}},
        ]
        stdin = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in msgs)
        proc = subprocess.run([sys.executable, "-m", "plumbgate", "mcp"], input=stdin, capture_output=True,
                              text=True, cwd=ROOT, timeout=60)
        replies = {r["id"]: r for r in map(json.loads, proc.stdout.splitlines())}
        self.assertEqual(sorted(replies), list(range(1, 14)))  # nothing for the notification
        init = replies[1]["result"]
        self.assertEqual(init["capabilities"], {"tools": {}, "resources": {}, "prompts": {}})
        self.assertIn("never try to approve your own calls", init["instructions"])
        uris = {r["uri"] for r in replies[2]["result"]["resources"]}
        self.assertTrue({"plumbgate://schema/policy", "plumbgate://docs/writing-policies", "plumbgate://docs/approvals",
                         "plumbgate://docs/skill", "plumbgate://examples/support-refunds"} <= uris)
        schema = json.loads(replies[3]["result"]["contents"][0]["text"])
        self.assertEqual(schema["properties"]["default"], {"const": "deny", "description": "Default-deny is a hard invariant"})
        example = json.loads(replies[4]["result"]["contents"][0]["text"])
        plumbgate.Policy.from_dict(example["policy"])  # a valid policy
        self.assertEqual(replies[5]["error"]["code"], -32002)
        self.assertEqual(replies[6]["result"]["resourceTemplates"][0]["uriTemplate"], "plumbgate://examples/{id}")
        self.assertEqual({p["name"] for p in replies[7]["result"]["prompts"]},
                         {"write_policy", "review_pending_approvals", "explain_decision"})
        self.assertIn("refund bot", replies[8]["result"]["messages"][0]["content"]["text"])
        self.assertEqual(replies[9]["error"]["code"], -32602)
        tools = {t["name"] for t in replies[10]["result"]["tools"]}
        self.assertEqual(tools, {"check_call", "list_pending_approvals", "verify_audit", "get_reference"})
        guide = replies[11]["result"]["content"][0]["text"]
        self.assertTrue(guide.startswith("# Writing policies"), guide[:40])  # front matter stripped
        self.assertTrue(replies[12]["result"]["isError"])
        self.assertIn("support-refunds", replies[12]["result"]["content"][0]["text"])
        self.assertIn("PlumbGate", replies[13]["result"]["contents"][0]["text"])

    def test_no_tool_can_approve(self):
        from plumbgate.mcp_server import TOOLS

        for name in TOOLS:
            self.assertNotRegex(name, "approve|reject|cancel|run")


class PackagedReferenceTest(unittest.TestCase):
    def test_packaged_guides_match_the_docs(self):
        ref = ROOT / "plumbgate" / "reference"
        self.assertEqual((ref / "writing-policies.md").read_bytes(), (ROOT / "docs" / "WRITING_POLICIES.md").read_bytes())
        self.assertEqual((ref / "approvals.md").read_bytes(), (ROOT / "docs" / "APPROVALS.md").read_bytes())

    def test_schema_matches_the_validator(self):
        from plumbgate import policy

        schema = json.loads((ROOT / "plumbgate" / "reference" / "policy.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(schema["properties"]), {"name", "default", "rules"})
        self.assertEqual(set(schema["$defs"]["rule"]["properties"]), {"action", "decision", "reason", "match", "params"})
        self.assertEqual(set(schema["$defs"]["param"]["properties"]), policy._PARAM_SPEC_KEYS)
        self.assertEqual(set(schema["$defs"]["param"]["properties"]["type"]["enum"]), set(policy._PARAM_TYPES))
        self.assertEqual(set(schema["$defs"]["rule"]["properties"]["decision"]["enum"]), policy.VALID_DECISIONS)


class PackagingFilesTest(unittest.TestCase):
    def test_server_json(self):
        server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
        self.assertEqual(server["name"], "io.github.plumbnote/plumbgate")
        self.assertLessEqual(len(server["description"]), 100)
        [pkg] = server["packages"]
        self.assertEqual((pkg["registryType"], pkg["identifier"]), ("pypi", "plumbgate"))
        self.assertEqual({server["version"], pkg["version"]}, {plumbgate.__version__})
        self.assertEqual(pkg["packageArguments"], [{"type": "positional", "value": "mcp"}])
        self.assertIn("mcp-name: io.github.plumbnote/plumbgate", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_plugin_and_marketplace(self):
        plugin_dir = ROOT / "plugins" / "plumbgate"
        manifests = [json.loads((plugin_dir / p).read_text(encoding="utf-8"))
                     for p in ("plugin.json", ".claude-plugin/plugin.json")]
        self.assertEqual({m["version"] for m in manifests}, {plumbgate.__version__})
        mcp_cfg = json.loads((plugin_dir / "mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(mcp_cfg["mcpServers"]["plumbgate"]["args"], ["plumbgate", "mcp"])
        self.assertEqual((plugin_dir / "skills" / "plumbgate" / "SKILL.md").read_bytes(),
                         (ROOT / "plumbgate" / "skill" / "SKILL.md").read_bytes())
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        [entry] = market["plugins"]
        self.assertEqual(entry["source"], "./plugins/plumbgate")
        self.assertEqual(entry["version"], plumbgate.__version__)

    def test_no_old_username(self):
        old = "stepan" + "4002"
        for path in ROOT.rglob("*"):
            if ".git" in path.parts or not path.is_file() or path.suffix in (".png", ".gif", ".ico", ".pyc"):
                continue
            self.assertNotIn(old, path.read_text(encoding="utf-8", errors="ignore"), path)


class ActionCommentTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import action_comment

        self.mod = action_comment
        self.calls = []

    def fake(self, existing):
        def request(method, url, body):
            self.calls.append((method, url, body))
            if method == "GET":
                return 200, existing
            return (200 if method == "PATCH" else 201), {}
        return request

    def test_posts_then_updates(self):
        ok, status, updated = self.mod.upsert_comment(self.fake([{"id": 1, "body": "other"}]), "o/r", 5, "hi", "k")
        self.assertEqual((ok, status, updated), (True, 201, False))
        self.assertEqual(self.calls[-1][0], "POST")
        self.assertTrue(self.calls[-1][2]["body"].startswith("<!-- plumbgate-report:k -->"))
        ok, _, updated = self.mod.upsert_comment(
            self.fake([{"id": 7, "body": "<!-- plumbgate-report:k -->\nold"}]), "o/r", 5, "new", "k")
        self.assertTrue(ok and updated)
        self.assertEqual(self.calls[-1][:2], ("PATCH", "https://api.github.com/repos/o/r/issues/comments/7"))

    def test_read_only_token_is_not_ok(self):
        ok, status, _ = self.mod.upsert_comment(lambda m, u, b: (403, None), "o/r", 5, "x")
        self.assertEqual((ok, status), (False, 403))

    def test_marker_is_sanitised(self):
        self.assertEqual(self.mod.marker("a b-->"), "<!-- plumbgate-report:a_b--_ -->")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class ActionScriptTest(unittest.TestCase):
    """Runs action.yml's main step under bash with a `plumbgate` shim, like the runner would."""

    def run_step(self, **inputs):
        import re

        text = (ROOT / "action.yml").read_text(encoding="utf-8")
        script = re.search(r"id: run\n.*?run: \|\n(.*?)\n    - name:", text, re.S).group(1)
        script = "\n".join(line[8:] for line in script.splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            shim = tmp / "bin"
            shim.mkdir()
            exe = Path(sys.executable).as_posix()
            (shim / "plumbgate").write_text(f'#!/usr/bin/env bash\nexec "{exe}" -m plumbgate "$@"\n', encoding="utf-8")
            (shim / "plumbgate").chmod(0o755)
            (tmp / "step.sh").write_text(script, encoding="utf-8", newline="\n")
            env = {**os.environ, "GITHUB_OUTPUT": str(tmp / "out.txt"), "PG_OUT": str(tmp / "report"),
                   "PG_POLICIES": "", "PG_TESTS": "", "PG_CHECK_POLICY": "", "PG_CHECKS": "",
                   "PYTHONPATH": str(ROOT), **inputs}
            bash = shutil.which("bash")
            path_sep = ":" if os.name != "nt" else ";"
            env["PATH"] = str(shim) + path_sep + env["PATH"]
            proc = subprocess.run([bash, "-eo", "pipefail", str(tmp / "step.sh")], cwd=ROOT, env=env,
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            outputs = dict(line.split("=", 1) for line in (tmp / "out.txt").read_text().splitlines())
            summary = (tmp / "report" / "summary.md").read_text(encoding="utf-8") if (tmp / "report" / "summary.md").exists() else ""
            files = sorted(p.name for p in (tmp / "report").iterdir()) if (tmp / "report").exists() else []
            return outputs, summary, files, proc.stdout

    def test_clean(self):
        outputs, summary, files, _ = self.run_step(
            PG_POLICIES="examples/support-refunds/support-refunds.json", PG_TESTS="examples/support-refunds/*.tests.json")
        self.assertEqual(outputs, {"exit-code": "0", "passed": "true"})
        self.assertEqual(files, ["junit.xml", "report.html", "report.json", "report.md", "summary.md"])
        self.assertIn("7/7 passed", summary)

    def test_failed_test_is_1(self):
        outputs, summary, _, _ = self.run_step(PG_TESTS="examples/support-refunds/support-refunds.tests.json examples/ci-reports/failing.tests.json")
        self.assertEqual(outputs["exit-code"], "1")
        self.assertIn("**FAIL**", summary)

    def test_held_check_survives_as_4_even_with_a_failed_test(self):
        outputs, summary, _, _ = self.run_step(
            PG_TESTS="examples/ci-reports/failing.tests.json", PG_CHECK_POLICY="examples/support-refunds/support-refunds.json",
            PG_CHECKS="read_order --param order_id=A-1001\nrefund_order --param order_id=A-1001 --param-json amount=40\n")
        self.assertEqual(outputs["exit-code"], "4")
        self.assertIn("held for approval", summary)

    def test_bad_input_is_2(self):
        outputs, _, _, _ = self.run_step(PG_POLICIES="examples/nope/*.json")
        self.assertEqual(outputs["exit-code"], "2")
        outputs, _, _, _ = self.run_step(PG_CHECKS="read_order")
        self.assertEqual(outputs["exit-code"], "2")


if __name__ == "__main__":
    unittest.main()
