from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.keyword_index import KeywordHit
from app.retrieval.retriever import RawHit, Retriever


class Vector:
    def __init__(self, distance):
        self.distance = distance

    def query(self, repo_id, embedding, top_k):
        return [RawHit("a", "a.py", 1, 2, self.distance)]


class Keywords:
    def search(self, repo_id, question, limit):
        return [KeywordHit("b", "b.py", 3, 4)]


def make(distance):
    return Retriever(
        lambda _q: [1.0], Vector(distance), top_k=2, keyword_search=Keywords()
    )


def test_item_in_both_rankings_comes_first():
    assert reciprocal_rank_fusion([["a", "b"], ["b", "c"]])[0] == "b"


def test_keyword_only_chunk_is_added_without_a_score():
    chunks = make(0.1).retrieve("r", "question")
    assert [c.path for c in chunks] == ["a.py", "b.py"]
    assert chunks[1].similarity is None


def test_keywords_do_not_override_a_refusal():
    assert make(0.95).retrieve("r", "question") == []