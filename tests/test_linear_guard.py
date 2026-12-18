"""Tests for hooks/linear_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp dirs, git reading no real config. The guard refuses an issue-tracker write in a level
session (L1-L3; LOOPKIT_LEVEL with LOOPKIT_SESSION, or a master plan); L0 and no level are untouched.

    python3 -W error::DeprecationWarning -m unittest tests/test_linear_guard.py
"""

# A failed match or lookup raises in a test, which fails it: the Optional rules would only add asserts.
# pyright: reportOptionalSubscript=false
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "linear_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
DENY = ("loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. "
        "Send it to chief-of-staff with SendMessage (find it with ListAgents): "
        "\"jira: <what, why, parent, owner, source>\" (\"linear: …\" is still accepted). Nothing was written.")
# Real tool names seen on the Atlassian servers (read-only look at session transcripts, and the claude.ai connector's
# documented names). Fixed lists: a new write verb must not slip through.
JIRA_WRITES = (
    "mcp__mcp-atlassian__jira_add_comment", "mcp__mcp-atlassian__jira_transition_issue",
    "mcp__mcp-atlassian__jira_create_issue", "mcp__mcp-atlassian__jira_update_issue",
    "mcp__claude_ai_Atlassian__createJiraIssue", "mcp__claude_ai_Atlassian__editJiraIssue",
    "mcp__claude_ai_Atlassian__transitionJiraIssue", "mcp__claude_ai_Atlassian__addCommentToJiraIssue",
    "mcp__claude_ai_Atlassian__addWorklogToJiraIssue", "mcp__claude_ai_Atlassian__createIssueLinkJira",
    "mcp__atlassian__jira_delete_issue", "mcp__jira__create_issue", "mcp__jira__createIssueLink", "mcp__jira__x",
    "mcp__plugin_jira_jira__assign_issue")
JIRA_READS = (
    "mcp__mcp-atlassian__jira_get_issue", "mcp__mcp-atlassian__jira_get_project_components",
    "mcp__mcp-atlassian__jira_get_transitions", "mcp__mcp-atlassian__jira_search",
    "mcp__mcp-atlassian__jira_search_projects", "mcp__claude_ai_Atlassian__getJiraIssue",
    "mcp__claude_ai_Atlassian__searchJiraIssuesUsingJql", "mcp__claude_ai_Atlassian__lookupJiraAccountId",
    "mcp__claude_ai_Atlassian__getTransitionsForJiraIssue", "mcp__claude_ai_Atlassian__fetchJira",
    "mcp__jira__list_issues", "mcp__jira__get_issue", "mcp__jira__whoami",
    "mcp__mcp-atlassian__jira_download_attachments", "mcp__mcp-atlassian__jira_batch_get_changelogs",
    "mcp__claude_ai_Atlassian__getVisibleJiraProjects", "mcp__claude_ai_Atlassian__search",
    "mcp__atlassian__atlassianUserInfo", "mcp__claude_ai_Atlassian__atlassianUserInfo")
CONFLUENCE_WRITES = (  # the owner's ruling: Confluence docs are created by the L0 or the owner
    "mcp__mcp-atlassian__confluence_create_page", "mcp__mcp-atlassian__confluence_update_page",
    "mcp__claude_ai_Atlassian__createConfluencePage", "mcp__claude_ai_Atlassian__updateConfluencePage",
    "mcp__mcp-atlassian__confluence_delete_page", "mcp__mcp-atlassian__confluence_add_comment",
    "mcp__claude_ai_Atlassian__createConfluenceFooterComment")
NOT_TRACKER = (  # Confluence reads of an Atlassian server, and other servers
    "mcp__mcp-atlassian__confluence_search", "mcp__mcp-atlassian__confluence_get_page",
    "mcp__claude_ai_Atlassian__getConfluencePage", "mcp__claude_ai_Atlassian__searchConfluenceUsingCql",
    "mcp__claude_ai_Atlassian__getConfluenceSpaces", "mcp__claude_ai_Atlassian__getAccessibleAtlassianResources",
    "mcp__foo__create_jira_thing", "mcp__notjira__create_issue", "mcp__jiraffe__x")
ATLASSIAN_WRITES = (  # on an Atlassian server every tool but Confluence goes through the read list
    "mcp__claude_ai_Atlassian__createIssueLink", "mcp__mcp-atlassian__jira_batch_create_issues",
    "mcp__mcp-atlassian__jira_create_issue_link", "mcp__atlassian__atlassianCreateThing", "mcp__unatlassian__createJira")
LINEAR_NAMES = (  # "linear" anywhere in the server name, as main matches it
    "mcp__mylinear__save_issue", "mcp__linearapp__save_issue", "mcp__linear_tools__save_issue",
    "mcp__claude_ai_Linear_App__save_issue", "mcp__linear.app__save_issue", "mcp__nonlinear__save_issue",
    "mcp__linearity__save_issue")
WRITES = ("mcp__claude_ai_Linear__save_issue", "mcp__linear__create_comment")
# Names seen on the linear-server MCP on the owner's laptop (public API names). Fixed lists: a new write verb must not slip through.
REAL_WRITES = tuple("mcp__linear-server__" + n for n in (
    "create_attachment", "create_attachment_from_upload", "create_issue_label", "delete_attachment", "delete_comment",
    "delete_diff_comment", "delete_home_resource", "delete_review_criterion", "delete_status_update", "mark_notification",
    "merge_diff", "prepare_attachment_upload", "prepare_file_upload", "request_linear_review", "resolve_diff_thread",
    "restore_issue_label", "restore_project_label", "retire_issue_label", "retire_project_label", "save_comment",
    "save_diff_comment", "save_document", "save_home_pin", "save_home_section", "save_issue", "save_issue_label",
    "save_milestone", "save_project", "save_project_label", "save_release", "save_release_note", "save_review_criterion",
    "save_status_update", "share_document", "share_issue", "submit_diff_review", "unshare_document", "unshare_issue",
    "update_diff", "update_diff_finding"))
REAL_READS = tuple("mcp__linear-server__" + n for n in (
    "extract_images", "get_agent_skill", "get_attachment", "get_diff", "get_diff_threads", "get_document", "get_issue",
    "get_issue_status", "get_milestone", "get_notifications", "get_project", "get_release", "get_release_note",
    "get_status_updates", "get_team", "get_template", "get_triage_responsibility", "get_user", "get_workspace",
    "list_agent_skills", "list_comments", "list_custom_views", "list_cycles", "list_diffs", "list_documents",
    "list_home_resources", "list_issue_labels", "list_issue_statuses", "list_issues", "list_milestones",
    "list_project_labels", "list_projects", "list_release_notes", "list_release_pipelines", "list_releases",
    "list_review_criteria", "list_teams", "list_templates", "list_users", "search_documentation", "whoami"))


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = os.path.realpath(cls.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", cls.repo], check=True, capture_output=True, env=GITENV)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_hook(self, tool, env=None, raw=None, cwd=None, extra=None):
        data = {"tool_name": tool, "tool_input": {"title": "x"}, "cwd": cwd or self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **(env or {})}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, tool, env, **kw):
        out, _ = self.run_hook(tool, env, **kw)
        self.assertIsNotNone(out, f"allowed: {tool}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual(h["permissionDecisionReason"], DENY)

    def allowed(self, tool, env=None, **kw):
        out, err = self.run_hook(tool, env, **kw)
        self.assertIsNone(out, f"refused: {tool}")
        return err

    def test_levels_1_to_3_are_refused(self):
        for lv in ("L1", "L2", "L3"):
            for tool in WRITES:
                self.refused(tool, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"})

    def test_a_subagent_is_refused_too(self):
        self.refused(WRITES[0], {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, extra={"agent_id": "a1", "agent_type": "general-purpose"})

    def test_l0_and_no_level_are_untouched(self):
        for tool in WRITES:
            self.allowed(tool, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})
            self.allowed(tool)
            self.allowed(tool, {"LOOPKIT_LEVEL": "L3"})  # a level with no session is no level

    def test_reads_pass(self):
        for tool in ("mcp__claude_ai_Linear__list_issues", "mcp__claude_ai_Linear__get_issue", "mcp__linear__search_issues"):
            self.allowed(tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"})

    def test_a_non_linear_tool_with_a_verb_passes(self):
        for tool in ("mcp__plugin_slack_slack__slack_create_todo", "mcp__github__create_issue", "Edit", "Bash"):
            self.allowed(tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"})

    def test_every_real_write_is_refused_and_every_real_read_passes(self):
        env = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
        for tool in REAL_WRITES:
            self.refused(tool, env)
        for tool in REAL_READS:
            self.allowed(tool, env)

    def test_only_the_part_after_the_last_double_underscore_counts(self):
        env = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}
        self.allowed("mcp__linear-create-server__list_issues", env)  # a verb in the server prefix
        self.allowed("mcp__linear_save__get_issue", env)
        self.refused("mcp__linear__get__delete_issue", env)  # the last part decides
        self.refused("mcp__linear__save_list_item", env)  # only the first word counts as the verb
        self.refused("mcp__linear__update_and_get", env)

    def test_camel_case_and_odd_names(self):
        env = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}
        self.refused("mcp__linear__issueCreate", env)  # not a read: refused
        self.refused("mcp__LINEAR__Add-Label", env)
        self.allowed("mcp__LINEAR__getIssue", env)
        self.allowed("mcp__linear__listComments", env)
        self.refused("mcp__linear__getsettings", env)  # one word "getsettings", not a read word

    def test_a_master_plan_gives_the_level(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            subprocess.run(["git", "init", "-q", "-b", "state/foo", d], check=True, capture_output=True, env=GITENV)
            os.makedirs(os.path.join(d, "docs", "plans"))
            plan = os.path.join(d, "docs", "plans", "2026-12-01-foo-master.md")
            with open(plan, "w", encoding="utf-8") as f:
                f.write("# T\n\nLevel: L2. Parent: lead.\n\n## Asks\n")
            self.refused(WRITES[0], {}, cwd=d)
            with open(plan, "w", encoding="utf-8") as f:
                f.write("# T\n\nLevel: L0. Parent: none.\n\n## Asks\n")
            self.allowed(WRITES[0], {}, cwd=d)

    def test_the_dropped_read_words_are_refused(self):
        env = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
        for n in ("query", "fetch", "read", "find"):
            self.refused("mcp__linear-server__" + n, env)

    def test_the_refusal_names_only_chief_of_staff(self):
        self.assertNotIn("chief-of-agents", DENY)
        self.assertNotIn("chief-of-agents", open(GUARD, encoding="utf-8").read())

    def test_an_import_error_fails_closed_at_a_level_with_one_line(self):
        with tempfile.TemporaryDirectory() as d:  # a copy of the hook beside a level.py that raises
            shutil.copy(GUARD, d)
            with open(os.path.join(d, "level.py"), "w", encoding="utf-8") as f:
                f.write("raise ImportError('broken level')\n")
            data = {"tool_name": WRITES[0], "tool_input": {}, "cwd": self.repo}
            p = subprocess.run([sys.executable, os.path.join(d, "linear_guard.py")], input=json.dumps(data),
                               capture_output=True, text=True, env={**GITENV, "LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"deny"', p.stdout)  # the level is L3 by the environment, and level.py cannot be read
        self.assertEqual(len(p.stderr.strip().splitlines()), 1, p.stderr)
        self.assertIn("refusing", p.stderr)

    def test_the_matcher_hits_any_case_of_linear(self):
        import re
        with open(os.path.join(os.path.dirname(GUARD), "hooks.json"), encoding="utf-8") as f:
            entries = json.load(f)["hooks"]["PreToolUse"]
        m = next(e["matcher"] for e in entries if "linear_guard" in json.dumps(e))
        for tool in WRITES + REAL_WRITES + ("mcp__LINEAR__x", "mcp__plugin_linear_linear__save_issue"):
            self.assertTrue(re.fullmatch(m, tool), tool)
        for tool in ("Bash", "mcp__foo__update_linear_regression", "mcp__claude_ai_Notion__nonlinear_x", "mcp__x__y",
                     "mcp__linear", "mcp__a__b__linear__c"):
            self.assertFalse(re.fullmatch(m, tool), tool)

    def test_jira_writes_are_refused_and_reads_pass(self):
        env = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}
        for tool in JIRA_WRITES:
            self.refused(tool, env)
            self.allowed(tool, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})
            self.allowed(tool)
        for tool in JIRA_READS + NOT_TRACKER:
            self.allowed(tool, env)

    def test_the_matcher_covers_jira_and_atlassian_servers(self):
        import re
        with open(os.path.join(os.path.dirname(GUARD), "hooks.json"), encoding="utf-8") as f:
            m = next(e["matcher"] for e in json.load(f)["hooks"]["PreToolUse"] if "linear_guard" in json.dumps(e))
        for tool in JIRA_WRITES + JIRA_READS + ("mcp__JIRA__x", "mcp__ATLASSIAN__createJiraIssue"):
            self.assertTrue(re.fullmatch(m, tool), tool)
        for tool in ("mcp__foo__createJiraIssue", "mcp__x__atlassian_thing", "mcp__plugin_slack_slack__send"):
            self.assertFalse(re.fullmatch(m, tool), tool)

    def test_the_server_part_decides_not_the_tool_name(self):
        env = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
        # "linear" in the TOOL part only is not Linear: a tool on another server is not a Linear write
        for tool in ("mcp__foo__update_linear_regression", "mcp__claude_ai_Notion__nonlinear_x", "mcp__foo__save_linear_issue",
                     "mcp__foo__linear"):
            self.allowed(tool, env)
        for tool in ("mcp__claude_ai_Linear__save_issue", "mcp__plugin_linear_linear__save_issue",
                     "mcp__linear-server__save_issue", "mcp__my.linear.eu__save_issue", "mcp__acme_linear__save_issue",
                     "mcp__acme-linear__save_issue", "mcp__Linear__save_issue", "mcp__linear__update_linear_regression"):
            self.refused(tool, env)

    def test_linear_anywhere_in_the_server_name_is_linear(self):
        env = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
        for tool in LINEAR_NAMES:
            self.refused(tool, env)
            self.allowed(tool, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})
            self.allowed(tool.rsplit("__", 1)[0] + "__get_issue", env)  # its reads pass

    def test_every_tool_of_an_atlassian_server_but_confluence_is_judged(self):
        env = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}
        for tool in ATLASSIAN_WRITES + CONFLUENCE_WRITES:
            self.refused(tool, env)
            self.refused(tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"})
            self.allowed(tool)  # no level: untouched
            self.allowed(tool, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})

    def test_bad_json_fails_closed_at_levels_and_open_without_one(self):
        for raw in ("not json", "", "[]", json.dumps({"tool_name": 7})):
            err = self.allowed("", {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}, raw=raw)
            self.assertEqual(len(err.strip().splitlines()), 1, err)
            self.allowed("", raw=raw)
            out, err = self.run_hook("", {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, raw=raw)
            self.assertIsNotNone(out, raw)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertEqual(len(err.strip().splitlines()), 1, err)
            self.assertIn("refusing", err)


if __name__ == "__main__":
    unittest.main()
