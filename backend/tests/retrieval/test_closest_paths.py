from app.retrieval.retriever import RawHit, Retriever


class Search:
    def __init__(self, hits):
        self.hits = hits

    def query(self, repo_id, embedding, top_k):
        return self.hits[:top_k]


def test_closest_paths_ignores_the_threshold_and_removes_duplicates():
    hits = [
        RawHit("x", "a.py", 1, 2, 0.9),
        RawHit("x", "a.py", 3, 4, 0.8),
        RawHit("x", "b.py", 1, 2, 0.7),
    ]
    retriever = Retriever(lambda _q: [1.0], Search(hits), min_similarity=0.9)
    assert retriever.retrieve("repo", "q") == []
    assert retriever.closest_paths("repo", "q") == ["a.py", "b.py"]


def test_closest_paths_is_empty_for_a_blank_question():
    retriever = Retriever(lambda _q: [1.0], Search([RawHit("x", "a.py", 1, 2, 0.1)]))
    assert retriever.closest_paths("repo", "  ") == []
