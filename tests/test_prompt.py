from transformers import AutoTokenizer

from textcoder.coding import _HF_MODEL_NAME, _get_initial_input

PROMPT = (
    "<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n"
    "Cutting Knowledge Date: December 2023\n"
    "Today Date: 26 Jul 2024\n\n"
    "You are a typical Twitter user. Respond with your tweet.<|eot_id|>"
    "<|start_header_id|>assistant<|end_header_id|>\n\n"
)


def test_prompt():
    tokenizer = AutoTokenizer.from_pretrained(_HF_MODEL_NAME)
    assert tokenizer is not None
    input_ids = _get_initial_input(tokenizer)["input_ids"][0].tolist()
    assert tokenizer.decode(input_ids) == PROMPT
