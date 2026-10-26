import os
import shutil
import subprocess


class Vcs:
    """Seam for git: one checkout at `path`, git run through subprocess."""

    def __init__(self, path: str):
        self.path = path
        # output of the last failed git command, the reason a task is blocked
        self.failure = ""

    def exists(self) -> bool:
        # a bare dir is not enough: git -C on it would act on the repo above
        return os.path.exists(os.path.join(self.path, ".git"))

    def git(
        self, *args: str, check: bool = False, **kwargs
    ) -> subprocess.CompletedProcess:
        """Run git here with its output captured, never printed. A failure is
        kept in `self.failure`, and raised when `check` is set."""
        kwargs.setdefault("capture_output", True)
        kwargs.setdefault("text", True)
        result = subprocess.run(["git", "-C", self.path, *args], **kwargs)
        if result.returncode:
            self.failure = f"{result.stderr or ''}{result.stdout or ''}".strip()
            if check:
                raise subprocess.CalledProcessError(
                    result.returncode, result.args, result.stdout, result.stderr
                )
        return result

    def config(self, key: str) -> str:
        """Value of git config `key`, or "" when it is unset."""
        return self.git("config", key).stdout.strip()

    def clone(self, repo: str, branch: str, new_branch: str) -> None:
        """Clone `branch` of `repo` here and start `new_branch` from it."""
        if not self.exists():
            # cloning into an existing empty directory is fine
            os.makedirs(self.path, exist_ok=True)
            # -C changes directory first: a relative `repo` must be made absolute
            self.git("clone", "-b", branch, os.path.abspath(repo), ".", check=True)
            self.git("checkout", "-b", new_branch, check=True)

    def commit(self, message: str) -> bool:
        if self.exists():
            self.git("add", ".", check=True)
            if self.git("diff", "--cached", "--quiet").returncode:
                self.git("commit", "-m", message, check=True)
                return True
        return False

    def unpushed(self) -> bool:
        """Whether HEAD has commits that no remote branch has yet."""
        out = self.git(
            "rev-list",
            "-n1",
            "HEAD",
            "--not",
            "--remotes",
            check=True,
        )
        return bool(out.stdout.strip())

    def push(self, branch: str) -> None:
        # the agent may have rebuilt the task branch from the base
        self.git("push", "--force-with-lease", "-u", "origin", branch, check=True)

    def refresh(self, branch: str) -> bool:
        """Fetch origin and rebase the current branch onto the latest
        `branch`; on a conflict the rebase is left in progress for the agent
        to resolve and False returned."""
        self.git("fetch", "--prune", "origin", check=True)
        return self.git("rebase", "--autostash", f"origin/{branch}").returncode == 0

    def rebasing(self) -> bool:
        git_dir = os.path.join(self.path, ".git")
        return any(
            os.path.isdir(os.path.join(git_dir, state))
            for state in ("rebase-merge", "rebase-apply")
        )

    def conflicted(self) -> bool:
        """Whether files with unresolved merge conflicts are left."""
        result = self.git("diff", "--name-only", "--diff-filter=U")
        return bool(result.stdout.strip())

    def contains(self, ref: str) -> bool:
        """Whether the checked-out branch is built on top of `ref`."""
        return self.git("merge-base", "--is-ancestor", ref, "HEAD").returncode == 0

    def has_branch(self, name: str) -> bool:
        return self.rev(f"refs/heads/{name}") is not None

    def unmerged_branches(self, base: str) -> list[str]:
        unmerged = self.git(
            "branch",
            "--no-merged",
            base,
            "--format=%(refname:short)",
            check=True,
        )
        # a release branch only carries merge commits from base: not unmerged
        return [
            branch
            for branch in unmerged.stdout.split()
            if self.git("log", "--no-merges", "--format=%H", f"{base}..{branch}", check=True).stdout
        ]

    def is_clean(self) -> bool:
        status = self.git("status", "--porcelain", check=True)
        return not status.stdout

    def rev(self, ref: str) -> str | None:
        result = self.git("rev-parse", "-q", "--verify", ref)
        return result.stdout.strip() if result.returncode == 0 else None

    def remove(self) -> None:
        if os.path.isdir(self.path):
            shutil.rmtree(self.path)
