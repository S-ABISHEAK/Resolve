from resolve_cli.verify.docker_runner import parse_test_output, write_container_log
from resolve_cli.verify.language_detect import LanguageProfile

_PYTHON_PROFILE = LanguageProfile(
    language="python",
    manifest_file="pyproject.toml",
    docker_image="python:3.12-slim",
    install_command=["pip", "install", "pytest"],
    test_command=["pytest", "-q"],
)

_NODE_PROFILE = LanguageProfile(
    language="node",
    manifest_file="package.json",
    docker_image="node:20-slim",
    install_command=["npm", "ci"],
    test_command=["npm", "test"],
)


def test_parse_pytest_output_all_passed():
    output = "collected 12 items\n....\n12 passed in 0.12s\n"

    results = parse_test_output(_PYTHON_PROFILE, output)

    assert results.tests_run == 12
    assert results.tests_passed == 12
    assert results.tests_failed == 0


def test_parse_pytest_output_with_failures():
    output = "===== FAILURES =====\n2 failed, 10 passed in 1.23s\n"

    results = parse_test_output(_PYTHON_PROFILE, output)

    assert results.tests_run == 12
    assert results.tests_passed == 10
    assert results.tests_failed == 2


def test_parse_pytest_output_no_summary_line():
    results = parse_test_output(_PYTHON_PROFILE, "some unrelated error before pytest even started")

    assert results.tests_run == 0
    assert results.tests_passed == 0
    assert results.tests_failed == 0


def test_parse_node_jest_output_with_failures():
    output = "Tests:       1 failed, 11 passed, 12 total\n"

    results = parse_test_output(_NODE_PROFILE, output)

    assert results.tests_run == 12
    assert results.tests_passed == 11
    assert results.tests_failed == 1


def test_parse_node_jest_output_all_passed():
    output = "Tests:       12 passed, 12 total\n"

    results = parse_test_output(_NODE_PROFILE, output)

    assert results.tests_run == 12
    assert results.tests_passed == 12
    assert results.tests_failed == 0


def test_write_container_log_returns_file_url(tmp_path):
    url = write_container_log(tmp_path, "run123", "some container output")

    assert url.startswith("file://")
    log_path = url[len("file://") :]
    assert "some container output" in open(log_path).read()
