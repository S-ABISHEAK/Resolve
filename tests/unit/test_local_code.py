import subprocess

import pytest

from resolve_cli.adapters.code.local import LocalCode
from resolve_cli.types import RepoRef


@pytest.fixture
def plain_repo(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "foo.py").write_text("def add(a, b):\n    return a - b\n")
    return tmp_path, repo


@pytest.fixture
def git_repo(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "foo.py").write_text("def add(a, b):\n    return a - b\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@b.com", "-c", "user.name=a", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )
    return tmp_path, repo


def test_clone_or_fetch_repo_copies_fixture(plain_repo):
    root, repo = plain_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    cloned_path = lc.clone_or_fetch_repo(ref, "HEAD")

    assert cloned_path != str(repo)
    assert (repo / "foo.py").read_text() == open(f"{cloned_path}/foo.py").read()


def test_clone_or_fetch_repo_missing_fixture_raises(tmp_path):
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    ref = RepoRef(host="local", slug="does-not-exist")

    with pytest.raises(FileNotFoundError):
        lc.clone_or_fetch_repo(ref, "HEAD")


def test_get_file_reads_working_tree(plain_repo):
    root, _ = plain_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    content = lc.get_file(ref, "foo.py", "HEAD")

    assert "def add(a, b):" in content


def test_get_file_missing_path_raises(plain_repo):
    root, _ = plain_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    with pytest.raises(FileNotFoundError):
        lc.get_file(ref, "nope.py", "HEAD")


def test_search_code_finds_literal_match(plain_repo):
    root, _ = plain_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    matches = lc.search_code(ref, "def add")

    assert any(m["path"] == "foo.py" and m["line"] == 1 for m in matches)


def test_open_pull_request_records_and_returns_url(plain_repo):
    root, _ = plain_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    url = lc.open_pull_request(ref, "fix-branch", "Fix add", "body text", True)

    assert url == "local://myrepo/pulls/1"
    assert lc.opened_prs["myrepo"][0]["title"] == "Fix add"
    assert lc.opened_prs["myrepo"][0]["draft"] is True


def test_list_ci_runs_reads_fixture_file(plain_repo):
    root, repo = plain_repo
    (repo / ".ci_runs.json").write_text(
        '[{"branch": "main", "status": "success"}, {"branch": "other", "status": "failure"}]'
    )
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    runs = lc.list_ci_runs(ref, "main")

    assert runs == [{"branch": "main", "status": "success"}]


def test_list_ci_runs_no_fixture_file_returns_empty(plain_repo):
    root, _ = plain_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")

    assert lc.list_ci_runs(ref, "main") == []


def test_commit_and_push_applies_diff_on_new_branch_and_restores_base(git_repo):
    root, repo = git_repo
    lc = LocalCode(root_dir=root, work_dir=root / "work")
    ref = RepoRef(host="local", slug="myrepo")
    diff = (
        "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n-    return a - b\n+    return a + b\n"
    )

    lc.commit_and_push(ref, "resolve/fix-add", "HEAD", diff, "Fix add sign error")

    branch_content = subprocess.run(
        ["git", "show", "resolve/fix-add:foo.py"], cwd=repo, capture_output=True, text=True
    ).stdout
    base_content = subprocess.run(
        ["git", "show", "HEAD:foo.py"], cwd=repo, capture_output=True, text=True
    ).stdout

    assert "return a + b" in branch_content
    assert "return a - b" in base_content
    assert lc.pushed_branches["myrepo"]["resolve/fix-add"] == "Fix add sign error"
