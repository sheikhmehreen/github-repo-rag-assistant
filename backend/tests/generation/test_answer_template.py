from app.generation.answer_template import AnswerTemplate
from app.generation.citations import Citation
from app.generation.prompt_builder import NOT_FOUND_ANSWER, PromptBuilder
from app.retrieval.retriever import RetrievedChunk
from scripts.eval_lib import _without_file_list

CITES = [Citation("auth.py", 4, 8)]


def render(raw):
    return AnswerTemplate().render(raw, CITES)


def test_adds_label_and_backend_file_list():
    assert render("JWT is used.") == (
        "**Answer:** JWT is used.\n\n**Files used:**\n- `auth.py:4-8`"
    )


def test_replaces_invented_files_and_keeps_missing_line_last():
    out = render(
        "**Answer:** Yes.\n\n**Files used:**\n- fake.py:1\n"
        "Not found in the repo: token expiry."
    )
    assert "fake.py" not in out
    assert out.count("**Answer:**") == 1
    assert out.endswith("**Not found in the repo:** token expiry.")


def test_closes_cut_off_code_block():
    assert render("```python\nx = 1").count("```") == 2


def test_refusal_is_detected_behind_a_label():
    template = AnswerTemplate()
    assert template.is_refusal(f"**Answer:** {NOT_FOUND_ANSWER}", NOT_FOUND_ANSWER)
    assert not template.is_refusal("Not found in the repo: x", NOT_FOUND_ANSWER)
    assert render("Not found in the repo: x") is None


def test_context_names_the_language():
    built = PromptBuilder().build("q", [RetrievedChunk("x", "a.py", 1, 2, 0.9)])
    assert 'lines="1-2" language="python"' in built.user


def test_scoring_ignores_the_file_list():
    assert "auth" not in _without_file_list(render("Yes."))
