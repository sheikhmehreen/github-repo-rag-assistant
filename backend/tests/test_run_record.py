from scripts.run_record import collect


def test_run_record_has_setup_and_no_secrets():
    record = collect()
    assert {"commit_sha", "model", "threshold", "llm_timeout_s"} <= record.keys()
    assert not any("key" in name or "token" in name for name in record)


def test_run_record_has_the_reranking_setup():
    record = collect()
    assert {"rerank_enabled", "rerank_model", "rerank_candidates"} <= record.keys()
