import codecs
from typing import Literal

from transformers import PreTrainedTokenizerBase


def _bytes_to_unicode() -> dict[int, str]:
    """Returns the byte-level BPE mapping from each byte to the character that
    stands for it in token strings."""
    printable = [
        *range(ord("!"), ord("~") + 1),
        *range(ord("¡"), ord("¬") + 1),
        *range(ord("®"), ord("ÿ") + 1),
    ]
    others = [b for b in range(256) if b not in printable]
    return {
        **{b: chr(b) for b in printable},
        **{b: chr(256 + i) for i, b in enumerate(others)},
    }


def _utf8_state(data: bytes) -> Literal["complete", "partial", "invalid"]:
    """Takes bytes and returns whether they are complete UTF-8, valid UTF-8
    that ends mid-character, or invalid UTF-8."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        decoder.decode(data, final=False)
    except UnicodeDecodeError:
        return "invalid"
    return "partial" if decoder.getstate()[0] else "complete"


class CanonicalSequence:
    """A sequence of generated tokens that equals the tokenizer's own parse of
    its text whenever the text ends on a complete character."""

    def __init__(self, tokenizer: PreTrainedTokenizerBase):
        self._tokenizer = tokenizer
        self._byte_decoder = {c: b for b, c in _bytes_to_unicode().items()}
        self._ids: list[int] = []
        self._bytes = b""

    def _token_bytes(self, token_id: int) -> bytes:
        token = self._tokenizer.convert_ids_to_tokens(token_id)
        assert isinstance(token, str)
        return bytes(self._byte_decoder[c] for c in token)

    def append(self, token_id: int):
        self._ids.append(token_id)
        self._bytes += self._token_bytes(token_id)

    def allows(self, token_id: int) -> bool:
        data = self._bytes + self._token_bytes(token_id)
        state = _utf8_state(data)
        if state == "partial":
            # checked by the token that completes the character
            return True
        return state == "complete" and self._tokenizer.encode(
            data.decode(), add_special_tokens=False
        ) == [*self._ids, token_id]

    def can_end(self) -> bool:
        return _utf8_state(self._bytes) == "complete"
