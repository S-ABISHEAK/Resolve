from resolve_cli.retrieval import ripgrep


def test_search_finds_literal_match(tmp_path):
    (tmp_path / "foo.py").write_text("def add(a, b):\n    return a + b\n")

    matches = ripgrep.search(tmp_path, "def add")

    assert len(matches) == 1
    assert matches[0].path == "foo.py"
    assert matches[0].line == 1


def test_search_no_match_returns_empty(tmp_path):
    (tmp_path / "foo.py").write_text("def add(a, b):\n    return a + b\n")

    assert ripgrep.search(tmp_path, "nonexistent_symbol") == []


def test_search_python_fallback_used_when_rg_missing(tmp_path, monkeypatch):
    (tmp_path / "foo.py").write_text("CartEmptyError raised here\n")

    import subprocess

    def fake_run(*args, **kwargs):
        raise FileNotFoundError("rg not found")

    monkeypatch.setattr(subprocess, "run", fake_run)

    matches = ripgrep.search(tmp_path, "CartEmptyError")

    assert len(matches) == 1
    assert matches[0].path == "foo.py"


def test_search_respects_max_results(tmp_path):
    lines = "\n".join(f"target line {i}" for i in range(10))
    (tmp_path / "foo.txt").write_text(lines)

    matches = ripgrep.search(tmp_path, "target", max_results=3)

    assert len(matches) <= 3
