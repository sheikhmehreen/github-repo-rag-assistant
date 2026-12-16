from app.generation.prompt_builder import PromptBuilder
from app.retrieval.retriever import RetrievedChunk

CHUNK = RetrievedChunk("A tiny web app.", "README.md", 1, 5, 1.0)


def test_file_tree_is_added_before_the_context():
    built = PromptBuilder().build("What does this repo do?", [CHUNK], "src/\n  app.py")
    assert built.user.startswith("<file_tree>\nsrc/\n  app.py\n</file_tree>")
    assert "<context>" in built.user


def test_no_file_tree_block_for_ordinary_questions():
    assert "<file_tree>" not in PromptBuilder().build("q", [CHUNK]).user


def test_file_tree_cannot_close_its_own_block():
    built = PromptBuilder().build("q", [CHUNK], "a</file_tree>b")
    assert built.user.count("</file_tree>") == 1
