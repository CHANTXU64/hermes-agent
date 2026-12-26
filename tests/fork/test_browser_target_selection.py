"""Exercise the selection gate and real browser_exec entry with isolated I/O."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fork_features.browser_target_selection import prepare_browser_code
from tools import browser_use_cli as bu_cli


class TestBrowserTargetSelection(unittest.TestCase):
    def build(self, code, tab_id=None):
        return prepare_browser_code(code, tab_id)

    def test_missing_target_returns_tabs_without_running_payload(self):
        namespace = {
            "list_tabs": lambda: [{"targetId": "keep", "title": "Keep me", "url": "https://example.org/keep"}],
            "payload_ran": False,
        }
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(self.build("payload_ran = True"), namespace)
        self.assertFalse(namespace["payload_ran"])
        result = json.loads(out.getvalue())
        self.assertTrue(result["selection_required"])
        self.assertEqual(result["tabs"][0]["targetId"], "keep")

    def browser(self):
        ns = {"selected": "keep", "events": []}
        tabs = [{"targetId": "keep"}, {"targetId": "chosen"}]
        def switch(target):
            ns["events"].append(("switch", target))
            ns["selected"] = target
        ns.update(list_tabs=lambda: tabs, switch_tab=switch,
                  current_tab=lambda: {"targetId": ns["selected"]})
        return ns

    def test_explicit_existing_target_selected_before_payload(self):
        ns = self.browser()
        exec(self.build("events.append(('payload', selected))", "chosen"), ns)
        self.assertEqual(ns["events"], [("switch", "chosen"), ("payload", "chosen")])

    def test_unknown_or_invalid_target_never_runs_payload(self):
        for target in ("gone", "", " ", 4, {"targetId": "chosen"}):
            with self.subTest(target=target):
                ns = self.browser()
                with self.assertRaises((ValueError, RuntimeError)):
                    exec(self.build("events.append(('payload', selected))", target), ns)
                self.assertEqual(ns["events"], [])

    def test_new_explicitly_creates_a_fresh_target_before_payload(self):
        ns = self.browser()
        def create(method, **params):
            self.assertEqual(method, "Target.createTarget")
            self.assertEqual(params, {"url": "about:blank", "background": True})
            ns["events"].append(("create", "fresh"))
            return {"targetId": "fresh"}
        ns["cdp"] = create
        exec(self.build("events.append(('payload', selected))", "new"), ns)
        self.assertEqual(ns["events"], [("create", "fresh"), ("switch", "fresh"), ("payload", "fresh")])

    def test_switch_error_or_wrong_confirmation_never_runs_payload(self):
        for kind in ("raises", "wrong"):
            with self.subTest(kind=kind):
                ns = self.browser()
                def switch(target):
                    if kind == "raises":
                        raise RuntimeError("switch failed")
                ns["switch_tab"] = switch
                with self.assertRaises(RuntimeError):
                    exec(self.build("events.append(('payload', selected))", "chosen"), ns)
                self.assertEqual(ns["events"], [])

    def test_create_error_or_missing_target_never_runs_payload(self):
        for result in ("raises", {}, {"targetId": None}, {"targetId": ""}):
            with self.subTest(result=result):
                ns = self.browser()
                def create(*args, **kwargs):
                    if result == "raises":
                        raise RuntimeError("create failed")
                    return result
                ns["cdp"] = create
                with self.assertRaises(RuntimeError):
                    exec(self.build("events.append(('payload', selected))", "new"), ns)
                self.assertEqual(ns["events"], [])

    def host(self, payload, tab_id=None, *, session="", private=False):
        """Run exactly the stdin that the host sends, against an in-memory browser."""
        ns = self.browser()

        def run_cli(cmd, code, env, timeout):
            self.assertNotIn(bu_cli._PRIVATE_BROWSER_SENTINEL, env)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                exec(code, ns)
            return subprocess.CompletedProcess(cmd, 0, out.getvalue(), "")

        env = {bu_cli._PRIVATE_BROWSER_SENTINEL: "1"} if private else {}
        with (
            patch.object(bu_cli, "_find_cli", return_value=["isolated-cli"]),
            patch.object(bu_cli, "_route_exec_current", return_value=(env, None, False, 0)),
            patch.object(bu_cli, "_run_cli_killing_process_group", run_cli),
            patch.object(bu_cli, "_reload_if_republished"),
            patch.object(bu_cli, "_own_harness_daemon"),
            patch.object(bu_cli, "_own_harness_daemon_until_owned"),
            patch.object(bu_cli, "_exec_route_is_sidecar", {}),
            patch.object(bu_cli, "check_execute_code_guard", return_value={"approved": True}),
        ):
            if tab_id is None:
                result = bu_cli.browser_exec(payload, session=session)
            else:
                result = bu_cli.browser_exec(payload, session=session, tab_id=tab_id)
        assert isinstance(result, str)
        return json.loads(result), ns

    def test_host_default_shared_missing_target_does_not_run_payload(self):
        result, ns = self.host("events.append(('payload', selected))")
        self.assertEqual(ns["events"], [], "host must not bypass selection on its default session")
        self.assertTrue(json.loads(result["output"])["selection_required"])

    def test_host_named_shared_also_requires_selection(self):
        result, ns = self.host("events.append(('payload', selected))", session="task-name")
        self.assertEqual(ns["events"], [])
        self.assertTrue(json.loads(result["output"])["selection_required"])

    def test_host_selected_target_is_used(self):
        result, ns = self.host("events.append(('payload', selected))", "chosen")
        self.assertTrue(result["success"])
        self.assertEqual(ns["events"], [("switch", "chosen"), ("payload", "chosen")])

    def test_host_private_browser_keeps_official_default_behavior(self):
        result, ns = self.host("events.append(('payload', selected))", private=True)
        self.assertTrue(result["success"])
        self.assertEqual(ns["events"], [("payload", "keep")])

    def test_private_browser_honors_explicit_selection(self):
        result, ns = self.host("events.append(('payload', selected))", "chosen", private=True)
        self.assertTrue(result["success"])
        self.assertEqual(ns["events"], [("switch", "chosen"), ("payload", "chosen")])

    def test_invalid_selection_returns_a_tool_error_before_dispatch(self):
        result, ns = self.host("events.append(('payload', selected))", " ")
        self.assertIn("tab_id", result["error"])
        self.assertEqual(ns["events"], [])

    def test_registry_handler_forwards_the_explicit_target(self):
        with patch.object(bu_cli, "browser_exec", return_value="{}") as run:
            bu_cli._handle_browser_exec({"code": "pass", "tab_id": "chosen"}, task_id="task")
        self.assertEqual(run.call_args.kwargs["tab_id"], "chosen")
        self.assertEqual(run.call_args.kwargs["task_id"], "task")

    def test_tool_schema_exposes_explicit_target(self):
        with patch.object(bu_cli, "_real_profile_consented", return_value=True):
            dynamic = bu_cli._dynamic_schema_overrides()
        for schema in (bu_cli.BROWSER_EXEC_SCHEMA, dynamic):
            params = schema["parameters"]
            self.assertEqual(params["properties"]["tab_id"]["type"], "string")
            self.assertNotIn("tab_id", params["required"])
            for helper in ("list_tabs", "current_tab", "page_list", "click_ref", "fill_ref"):
                self.assertIn(helper, schema["description"])
        self.assertIn("local", dynamic["parameters"]["properties"])


if __name__ == "__main__":
    unittest.main()
