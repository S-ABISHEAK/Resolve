from resolve_cli.adapters.code.local import LocalCode
from resolve_cli.retrieval.hybrid import hybrid_locate
from resolve_cli.types import RepoRef

from tests.factories import make_repo_resolution, make_ticket_data


def test_hybrid_locate_ranks_literal_match_via_local_code(tmp_path, monkeypatch):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "cart.py").write_text(
        "class CartValidator:\n"
        "    def validate(self, cart):\n"
        '        """Raises CartEmptyError when the cart has no items."""\n'
        "        if not cart.items:\n"
        '            raise CartEmptyError("cart is empty")\n'
    )
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()

    # Force the deterministic lexical fallback instead of loading a real
    # embedding model in unit tests.
    from resolve_cli.retrieval import embeddings

    monkeypatch.setattr(
        embeddings,
        "_embedding_rank",
        lambda *a, **kw: (_ for _ in ()).throw(ImportError("no sentence-transformers")),
    )

    ticket_data = make_ticket_data(
        human_context='Users see "cart is empty" error unexpectedly.',
        log_content="CartEmptyError raised during checkout",
    )

    result = hybrid_locate(ticket_data, rr, lc)

    assert result.files
    assert result.files[0].path == "cart.py"
    assert 0.0 < result.confidence <= 0.85
    assert "CartEmptyError" in result.files[0].evidence


def test_hybrid_locate_no_search_terms_returns_zero_confidence(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    (repo / "foo.py").write_text("pass\n")
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()

    ticket_data = make_ticket_data(human_context="vague complaint", log_content="no useful info")

    result = hybrid_locate(ticket_data, rr, lc)

    assert result.files == []
    assert result.confidence == 0.0
