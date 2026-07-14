import base64
import subprocess

import pytest

from resolve_cli.adapters.code.github import (
    GitHubCode,
    _apply_diff_and_collect,
    _decode_file_content,
    _split_slug,
)

_FIX_DIFF = (
    "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n"
    " def add(a, b):\n-    return a - b\n+    return a + b\n"
)


def test_split_slug_valid():
    assert _split_slug("org/checkout-service") == ("org", "checkout-service")


def test_split_slug_invalid_raises():
    with pytest.raises(ValueError):
        _split_slug("not-a-valid-slug")


def test_decode_file_content_base64():
    encoded = base64.b64encode(b"hello world").decode()
    assert _decode_file_content({"content": encoded, "encoding": "base64"}) == "hello world"


def test_decode_file_content_plain_dict():
    assert _decode_file_content({"content": "raw text"}) == "raw text"


def test_decode_file_content_plain_string():
    assert _decode_file_content("just a string") == "just a string"


def test_decode_file_content_unexpected_shape_raises():
    with pytest.raises(ValueError):
        _decode_file_content(12345)


def test_apply_diff_and_collect_returns_changed_file_contents(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "foo.py").write_text("def add(a, b):\n    return a - b\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@b.com", "-c", "user.name=a", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )

    changed = _apply_diff_and_collect(repo, _FIX_DIFF)

    assert changed == [("foo.py", "def add(a, b):\n    return a + b\n")]


def test_apply_diff_and_collect_empty_diff_returns_empty(tmp_path):
    assert _apply_diff_and_collect(tmp_path, "") == []


def test_github_code_construction_reads_token_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token")

    gc = GitHubCode(mcp_server_url="https://example.invalid/mcp", work_dir=tmp_path / "work")

    assert gc._token == "secret-token"
    assert "secret-token@github.com" in gc._authenticated_clone_url("org", "repo")


def test_github_code_construction_no_token(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_PERSONAL_ACCESS_TOKEN", raising=False)

    gc = GitHubCode(mcp_server_url="https://example.invalid/mcp", work_dir=tmp_path / "work")

    assert gc._token is None
    assert gc._authenticated_clone_url("org", "repo") == "https://github.com/org/repo.git"
