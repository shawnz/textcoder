import pytest
from transformers import AutoTokenizer

from textcoder.canonical import CanonicalSequence, _bytes_to_unicode, _utf8_state
from textcoder.coding import _HF_MODEL_NAME

TEXT = "Just tried café au lait for the first time 😀\n\n#coffee"


@pytest.fixture(scope="module")
def tokenizer():
    tokenizer = AutoTokenizer.from_pretrained(_HF_MODEL_NAME)
    assert tokenizer is not None
    return tokenizer


def byte_token_id(tokenizer, byte: int) -> int:
    return tokenizer.convert_tokens_to_ids(_bytes_to_unicode()[byte])


def test_utf8_state():
    assert _utf8_state(b"") == "complete"
    assert _utf8_state("a😀".encode()) == "complete"
    assert _utf8_state("a😀".encode()[:-1]) == "partial"
    assert _utf8_state(b"\x80") == "invalid"
    assert _utf8_state(b"\xf0a") == "invalid"


def test_token_bytes(tokenizer):
    sequence = CanonicalSequence(tokenizer)
    ids = tokenizer.encode(TEXT, add_special_tokens=False)
    assert b"".join(sequence._token_bytes(i) for i in ids) == TEXT.encode()


def test_allows_tokenizer_parse(tokenizer):
    sequence = CanonicalSequence(tokenizer)
    for token_id in tokenizer.encode(TEXT, add_special_tokens=False):
        assert sequence.allows(token_id)
        sequence.append(token_id)
    assert sequence.can_end()


def test_rejects_other_parse(tokenizer):
    sequence = CanonicalSequence(tokenizer)
    sequence.append(byte_token_id(tokenizer, ord("h")))
    assert not sequence.allows(byte_token_id(tokenizer, ord("i")))


def test_partial_character(tokenizer):
    sequence = CanonicalSequence(tokenizer)
    emoji = "😀".encode()
    assert sequence.allows(byte_token_id(tokenizer, emoji[0]))
    sequence.append(byte_token_id(tokenizer, emoji[0]))
    assert not sequence.can_end()
    assert not sequence.allows(byte_token_id(tokenizer, ord("a")))
