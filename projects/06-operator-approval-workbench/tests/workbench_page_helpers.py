import json
import shutil
import subprocess
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app

# Just enough of a page to run the served workbench script unchanged in node.
# Two made-up approvals, A and B, are waiting. Routes that end with `broken`
# cannot be loaded, and `posts` collects the decision routes that were called.
_PAGE = r"""
const makeNode = () => {
  const node = {
    children: [], own: "", value: "", hidden: false, disabled: false,
    listeners: {}, className: "",
    classList: { add() {}, remove() {}, toggle() {} },
    appendChild(child) { node.children.push(child); return child; },
    removeChild(child) { node.children = node.children.filter((c) => c !== child); },
    addEventListener(type, fn) { (node.listeners[type] ||= []).push(fn); },
    focus() {},
    get firstChild() { return node.children[0] || null; },
    get textContent() {
      return node.own + node.children.map((c) => c.textContent).join(" ");
    },
    set textContent(text) { node.children = []; node.own = String(text); },
  };
  return node;
};
const ids = {};
globalThis.document = {
  getElementById: (id) => (ids[id] ||= makeNode()),
  createElement: makeNode,
};
const get = (id) => document.getElementById(id);
const fire = async (node, type) => {
  for (const fn of node.listeners[type] || []) fn({ preventDefault() {} });
  await new Promise((resolve) => setTimeout(resolve, 20));
};
const posts = [];
let broken = "";
let target = { repository: "owner/demo-repo", issue_number: 7 };
const approval = (id) => ({
  approval_id: id, run_id: id, status: "paused_for_approval", task: `task ${id}`,
  tool_name: "post_github_issue_comment", target,
  can_approve: true, can_reject: true, decision_history: [],
});
globalThis.fetch = async (path, options) => {
  const reply = (status, body) => ({
    ok: status < 400, status, text: async () => JSON.stringify(body),
  });
  if (options.method === "POST") {
    posts.push(path);
    return reply(200, { decision: "recorded" });
  }
  if (path === "/operator/approvals") {
    return reply(200, { approvals: [approval("A"), approval("B")] });
  }
  const id = path.split("/")[3];
  if (broken && path.endsWith(broken)) return reply(500, { detail: "Temporarily unavailable." });
  if (path.endsWith("/audit")) return reply(200, { events: [] });
  return reply(200, approval(id));
};
const useKey = async () => {
  get("api-key").value = "made-up-key";
  await fire(get("key-form"), "submit");
};
const open = (index) =>
  fire(get("approval-list").children[index].children[0], "click");
const press = async (id) => {
  if (!get("decision-form").hidden && !get(id).disabled) await fire(get(id), "click");
};
"""


def run_workbench(scenario: str) -> Any:
    """Run a scenario against the served script; return what it passes to `show`."""

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is needed to run the workbench script")

    script = TestClient(create_app()).get("/operator/workbench.js").text
    program = (
        f"{_PAGE}\nconst show = (value) => console.log(JSON.stringify(value));\n"
        f"{script}\n(async () => {{ {scenario} }})();"
    )
    done = subprocess.run(
        [node, "-"], input=program, capture_output=True, text=True, timeout=30
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)
