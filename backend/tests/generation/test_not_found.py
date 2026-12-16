from app.generation.not_found import NARROW_HINT, NotFoundMessage
from app.generation.prompt_builder import NOT_FOUND_ANSWER


def test_message_without_files_asks_for_a_narrower_question():
    assert NotFoundMessage().build([]) == f"{NOT_FOUND_ANSWER} {NARROW_HINT}"


def test_message_lists_unique_closest_files_up_to_the_limit():
    text = NotFoundMessage(max_files=2).build(["a.py", "a.py", "", "b.py", "c.py"])
    assert text.endswith("**Closest files:**\n- `a.py`\n- `b.py`")
    assert "c.py" not in text


def test_message_starts_with_the_model_sentinel():
    assert NotFoundMessage().build(["a.py"]).startswith(NOT_FOUND_ANSWER)
