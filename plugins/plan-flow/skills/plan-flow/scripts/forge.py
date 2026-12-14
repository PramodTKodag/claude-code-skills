"""Forge adapter: the only place that knows GitHub from Cursor Origin.

A forge hosts the repo and the work item a plan is written for. GitHub: an issue. Origin has no issues,
so the work item is a draft pull request whose title and description are the spec, and its comments
carry decisions. Everything forge-specific (URL shape, comment, publish and stack commands, auth probe)
lives here; the other scripts ask for a `Forge` and never branch on a host name.
"""

from dataclasses import dataclass
import re
from urllib.parse import urlparse

GITHUB_ISSUE = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/issues/(?P<number>[1-9][0-9]*)")
ORIGIN_PULL = re.compile(r"https://cursor\.com/codebase/[^/\s]+/[^/\s]+/pull/(?P<number>[1-9][0-9]*)")

WORK_ITEM_SHAPE = "https://github.com/<org>/<repo>/issues/<n> or https://cursor.com/codebase/<org>/<repo>/pull/<n>"


@dataclass(frozen=True)
class Forge:
    name: str
    hosts: tuple
    work_item: str  # what the plan is written for, as the executor reads it
    auth_command: tuple
    post_failure: str
    record_step: str
    publish_step: str
    stack_steps: str
    follow_up_step: str


GITHUB = Forge(
    name="github",
    hosts=("github.com",),
    work_item="issue",
    auth_command=("gh", "auth", "status"),
    post_failure="If `gh` fails, log the text there and tell the user.",
    record_step=("Issue record: when authorized, reconcile accepted decisions, non-goals and acceptance into the issue body "
                 "(the body is the execution contract); otherwise report the body as unreconciled. Never repost a decision already commented."),
    publish_step=("Push task branches and open the PR rows below in order against their bases. "
                  "`Closes #N` only on the row with keyword=Closes; `Refs #N` rows list the open criteria. Never merge."),
    stack_steps=(
        "Stack: rows are one chain, bottom first; its branches exist locally, so publish together here. "
        "With the official `github/gh-stack` extension: `gh stack init -b {trunk} <row branches in order>`, then `gh stack submit --auto` (linked draft PRs; the user marks them ready before `gh stack merge`). "
        "Otherwise push in row order and `gh pr create --draft --base <row base>`, each body listing the stack. "
        "The user merges bottom-up. Manual stack: retarget each later PR to {trunk} before its merge "
        "(squash-merge repo: `git rebase --onto origin/{trunk} <merged branch> <next branch>`; ask before the force push)."
    ),
    follow_up_step=("For truly affected repos create only separately authorized issues (generic behavior, acceptance, rollout order); "
                    "edit no other repo. If issue creation is unavailable, save a labelled draft and report it."),
)

ORIGIN = Forge(
    name="origin",
    hosts=("origin.cursor.com",),
    work_item="Origin pull request",
    auth_command=("origin", "auth", "status"),
    post_failure="If `origin pr comment` fails, log the text there and tell the user.",
    record_step=("Spec PR record: when authorized, reconcile accepted decisions, non-goals and acceptance into the spec PR description "
                 "(`origin pr edit <n> --body-file <file>`; the description is the execution contract); otherwise report it as unreconciled. "
                 "Never repost a decision already commented."),
    publish_step=("Push task branches and open the PR rows below in order against their bases with `origin pr create --draft --push`. "
                  "Origin has no close keywords: each row body links the spec PR URL, and the `Closes` row says it completes it; "
                  "`Refs` rows list the open criteria. Never merge."),
    stack_steps=(
        "Stack: rows are one chain, bottom first; its branches exist locally, so publish together here with `origin pr create --draft --push`: "
        "the bottom row against {trunk}, each later row with `--stack-on <PR number of the row below>`; check it with `origin stack view`. "
        "The user marks rows ready (`origin pr ready <n>`) and merges bottom-up; after a merge `origin stack sync` and `origin stack restack` move the rest, so no manual retarget is needed. "
        "Ask before any force push."
    ),
    follow_up_step=("Origin has no issues: for truly affected repos save one labelled draft per repo (generic behavior, acceptance, rollout order) "
                    "and report it; edit no other repo."),
)

FORGES = {forge.name: forge for forge in (GITHUB, ORIGIN)}


def forge_named(name):
    if name not in FORGES:
        raise ValueError(f"unknown forge {name!r}; use one of: {', '.join(FORGES)}")
    return FORGES[name]


def forge_of_remote(url):
    """Forge a git remote URL belongs to, or None. A GitHub-owned repo mirrored on Origin has an Origin remote: override with --forge."""
    if not url:
        return None
    host = urlparse(url).hostname if "://" in url else (url.split("@")[-1].split(":")[0] if "@" in url else "")
    host = (host or "").lower()
    return next((f for f in FORGES.values() if host in f.hosts), None)


def parse_work_item(url):
    """(forge, number) of a work item URL, or None."""
    found = GITHUB_ISSUE.fullmatch(url) if isinstance(url, str) else None
    if found:
        return GITHUB, found.group("number")
    found = ORIGIN_PULL.fullmatch(url) if isinstance(url, str) else None
    return (ORIGIN, found.group("number")) if found else None
