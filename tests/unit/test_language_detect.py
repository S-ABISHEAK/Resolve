import json

from resolve_cli.verify.language_detect import detect_language


def test_detects_python_from_pyproject(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')

    profile = detect_language(tmp_path)

    assert profile.language == "python"
    assert profile.manifest_file == "pyproject.toml"
    assert profile.test_command == ["pytest", "-q"]


def test_detects_python_from_requirements_txt(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask\n")

    profile = detect_language(tmp_path)

    assert profile.language == "python"
    assert "-r" in profile.install_command
    assert "requirements.txt" in profile.install_command


def test_detects_node_with_test_script(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": "jest"}}))

    profile = detect_language(tmp_path)

    assert profile.language == "node"
    assert profile.test_command == ["npm", "test", "--silent"]


def test_detects_node_with_lockfile_uses_ci_install(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": "jest"}}))
    (tmp_path / "package-lock.json").write_text("{}")

    profile = detect_language(tmp_path)

    assert profile.install_command == ["npm", "ci"]


def test_detects_node_without_test_script_falls_back_to_jest(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({}))

    profile = detect_language(tmp_path)

    assert profile.test_command == ["npx", "--yes", "jest", "--ci"]


def test_returns_none_for_unsupported_repo(tmp_path):
    (tmp_path / "README.md").write_text("hello")

    assert detect_language(tmp_path) is None


def test_python_takes_precedence_over_node(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": "jest"}}))

    profile = detect_language(tmp_path)

    assert profile.language == "python"
