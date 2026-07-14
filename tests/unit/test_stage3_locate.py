from resolve_cli.adapters.code.local import LocalCode
from resolve_cli.pipeline.stage3_locate import locate_code
from resolve_cli.types import RepoRef

from tests.factories import make_classification, make_config, make_repo_resolution, make_ticket_data


def test_easy_path_resolves_stack_trace_to_file(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "CartValidator.py").write_text("\n".join(f"line {i}" for i in range(1, 200)))
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()

    ticket_data = make_ticket_data(
        log_content="NullPointerException at CartValidator.py:142 when cart is empty"
    )

    result = locate_code(ticket_data, make_classification(), rr, make_config(), lc)

    assert result.confidence == 0.9
    assert len(result.files) == 1
    location = result.files[0]
    assert location.path == "CartValidator.py"
    assert location.line_range.start == 137
    assert location.line_range.end == 147
    assert "line 142" in location.evidence


def test_easy_path_includes_real_source_excerpt(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "cart.py").write_text(
        "class CartValidator:\n"
        "    def validate(self, cart):\n"
        '        """Raises CartEmptyError."""\n'
        "        if not cart.items:\n"
        '            raise CartEmptyError("cart is empty")\n'
    )
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()

    ticket_data = make_ticket_data(log_content="Error at cart.py:5")

    result = locate_code(ticket_data, make_classification(), rr, make_config(), lc)

    evidence = result.files[0].evidence
    assert "raise CartEmptyError" in evidence
    assert "class CartValidator" in evidence


def test_stack_trace_pointing_at_nonexistent_file_falls_back_to_hybrid(tmp_path, monkeypatch):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "real.py").write_text('raise CartEmptyError("cart is empty")\n')
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()

    from resolve_cli.retrieval import embeddings

    monkeypatch.setattr(
        embeddings,
        "_embedding_rank",
        lambda *a, **kw: (_ for _ in ()).throw(ImportError("no sentence-transformers")),
    )

    ticket_data = make_ticket_data(
        human_context='error is "cart is empty"',
        log_content="Error at ghost_file_that_does_not_exist.py:99",
    )

    result = locate_code(ticket_data, make_classification(), rr, make_config(), lc)

    # Falls through to hybrid retrieval since ghost_file doesn't resolve.
    assert result.confidence != 0.9
    if result.files:
        assert result.files[0].path == "real.py"


def test_no_stack_trace_and_no_hybrid_evidence_returns_zero_confidence(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "foo.py").write_text("pass\n")
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()

    ticket_data = make_ticket_data(human_context="vague", log_content="nothing useful")

    result = locate_code(ticket_data, make_classification(), rr, make_config(), lc)

    assert result.files == []
    assert result.confidence == 0.0
