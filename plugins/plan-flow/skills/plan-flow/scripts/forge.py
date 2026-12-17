"""Forge adapter: the only place that knows GitHub from Cursor Origin.

A forge hosts the repo and the work item a plan is written for. GitHub: an issue. Origin has no issues,
so the work item is a draft pull request whose title and description are the spec, and its comments
carry decisions. Everything forge-specific (URL shape, comment, publish and stack commands, auth probe)
lives here; the other scripts ask for a `Forge` and never branch on a host name.

Remote URLs and work item URLs are untrusted text (a cloned repo controls its own remotes), so both are
parsed once, strictly, and compared by exact host; anything odd is "unknown", never a guess.
"""

from dataclasses import dataclass
import re
from typing import NamedTuple
from urllib.parse import urlsplit

GITHUB_ISSUE = re.compile(r"https://github\.com/(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/issues/(?P<number>[1-9][0-9]*)")
ORIGIN_PULL = re.compile(r"https://cursor\.com/codebase/(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/(?P<number>[1-9][0-9]*)")

WORK_ITEM_SHAPE = "https://github.com/<org>/<repo>/issues/<n> or https://cursor.com/codebase/<org>/<repo>/pull/<n>"

HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
SCP_LIKE = re.compile(r"(?:[A-Za-z0-9._-]+@)?(?P<host>[A-Za-z0-9.-]+):(?!/)\S+")
URL_SCHEMES = ("https", "ssh")


@dataclass(frozen=True)
class Forge:
    name: str
    hosts: tuple
    work_item: str  # what the plan is written for, as the executor reads it
    auth_command: tuple
    post_failure: str
    record_step: str
    publish_step: str
    stack_steps: str  # formatted with {trunk} and {repo}
    follow_up_step: str


class WorkItem(NamedTuple):
    forge: Forge
    number: str
    repo: str  # <org>/<repo>


GITHUB = Forge(
    name="github",
    hosts=("github.com",),
    work_item="issue",
    auth_command=("gh", "auth", "status"),
    post_failure="If `gh` fails, log the text there and tell the user.",
    record_step=("Issue record: when authorized, reconcile accepted decisions, non-goals and acceptance into the issue body "
                 "(the body is the execution contract); otherwise report the body as unreconciled. Never repost a decision already commented."),
    publish_step=("Push task branches and open the PR rows below in order against their bases. "
                  "`Closes #N` only on the row with keyword=Closes, written exactly so (never `Closes issue #N`); `Refs #N` rows list the open criteria. Never merge."),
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
                 "(`origin pr edit <n> -R {repo} --body-file <file>`; the description is the execution contract); otherwise report it as unreconciled. "
                 "Never repost a decision already commented."),
    publish_step=("Push task branches and open the PR rows below in order against their bases with `origin pr create -R {repo} --draft --push`. "
                  "Origin has no close keywords: each row body links the spec PR URL, and the `Closes` row says it completes it; "
                  "`Refs` rows list the open criteria. Never merge."),
    stack_steps=(
        "Stack: rows are one chain, bottom first; its branches exist locally, so publish together here with `origin pr create -R {repo} --draft --push`: "
        "the bottom row against {trunk}, each later row with `--stack-on <PR number of the row below>`; check it with `origin stack view`. "
        "The user marks rows ready (`origin pr ready <n> -R {repo}`) and merges bottom-up; after a merge run `origin stack sync` (it restacks what was stacked on the merged PR), "
        "then `origin stack push --all`; ask before any force push."
    ),
    follow_up_step=("Origin has no issues: for truly affected repos save one labelled draft per repo (generic behavior, acceptance, rollout order) "
                    "and report it; edit no other repo."),
)

FORGES = {forge.name: forge for forge in (GITHUB, ORIGIN)}


def forge_named(name):
    if name not in FORGES:
        raise ValueError(f"unknown forge {name!r}; use one of: {', '.join(FORGES)}")
    return FORGES[name]


def remote_host(url):
    """Lowercase host of a git remote URL, or None for anything not strictly https://, ssh:// or scp-style.

    Parser differentials between git, curl and credential helpers (backslashes, control characters, empty hosts,
    userinfo tricks) are what a host allowlist gets bypassed with, so those shapes are rejected, not interpreted.
    """
    if not isinstance(url, str) or not url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in "\\%" for c in url):
        return None
    if "://" in url:
        try:
            parts = urlsplit(url)
            host, password = parts.hostname, parts.password
        except ValueError:
            return None
        if parts.scheme not in URL_SCHEMES or password is not None or not host or parts.netloc.count("@") > 1:
            return None
    else:
        found = SCP_LIKE.fullmatch(url)
        host = found.group("host").lower() if found else None
    return host if host and HOST.fullmatch(host) else None


def forge_of_remote(url):
    """Forge a git remote URL belongs to, or None (unknown host, odd URL)."""
    host = remote_host(url)
    return next((f for f in FORGES.values() if host in f.hosts), None)


def forge_of_remotes(urls):
    """(forge, ambiguous): the one forge all recognised remote URLs share; ambiguous when they name both."""
    found = {forge.name: forge for forge in map(forge_of_remote, urls) if forge}
    if len(found) > 1:
        return None, True
    return (next(iter(found.values())) if found else None), False


def parse_work_item(url):
    """WorkItem(forge, number, repo) of a work item URL, or None."""
    if not isinstance(url, str):
        return None
    for forge, pattern in ((GITHUB, GITHUB_ISSUE), (ORIGIN, ORIGIN_PULL)):
        found = pattern.fullmatch(url)
        if found:
            return WorkItem(forge, found.group("number"), found.group("repo"))
    return None
