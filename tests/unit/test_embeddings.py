from resolve_cli.retrieval import embeddings


def test_collect_signatures_extracts_functions_and_classes(tmp_path):
    (tmp_path / "cart.py").write_text(
        "class CartValidator:\n"
        "    def validate(self, cart):\n"
        '        """Raises CartEmptyError when the cart has no items."""\n'
        "        pass\n"
    )

    entries = embeddings.collect_signatures(tmp_path)

    names = {sig.split("(")[0] for _, _, sig in entries}
    assert "CartValidator" in names
    assert "validate" in names


def test_collect_signatures_skips_unparseable_files(tmp_path):
    (tmp_path / "broken.py").write_text("def broken(:\n")

    assert embeddings.collect_signatures(tmp_path) == []


def test_collect_signatures_no_python_files_returns_empty(tmp_path):
    (tmp_path / "notes.txt").write_text("hello")

    assert embeddings.collect_signatures(tmp_path) == []


def test_semantic_search_lexical_fallback_ranks_by_term_overlap(tmp_path, monkeypatch):
    (tmp_path / "cart.py").write_text(
        "def validate_cart(cart):\n"
        '    """Raises CartEmptyError when the cart has no items."""\n'
        "    pass\n"
        "\n"
        "def unrelated_thing():\n"
        '    """Does something else entirely."""\n'
        "    pass\n"
    )
    monkeypatch.setattr(
        embeddings,
        "_embedding_rank",
        lambda *a, **kw: (_ for _ in ()).throw(ImportError("no sentence-transformers")),
    )

    results = embeddings.semantic_search(tmp_path, "cart is empty", top_k=5)

    assert results
    assert results[0].signature.startswith("validate_cart")


def test_semantic_search_no_candidates_returns_empty(tmp_path):
    assert embeddings.semantic_search(tmp_path, "anything") == []
