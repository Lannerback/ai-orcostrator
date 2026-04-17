from orcostrator.workflow.json_clean import clean_llm_json, extract_first_json_array


def test_clean_llm_json_strips_json_fence() -> None:
    raw = """Here is the JSON:

```json
[
  {"a": 1}
]
```
"""
    out = clean_llm_json(raw)
    assert out.strip().startswith("[")
    assert '"a": 1' in out


def test_extract_first_json_array_with_prose_prefix() -> None:
    text = 'Some text\n[{"x": true}] trailing'
    assert extract_first_json_array(text) == '[{"x": true}]'


def test_clean_llm_json_plain_array() -> None:
    assert clean_llm_json('[{"task_id": "t1"}]') == '[{"task_id": "t1"}]'
