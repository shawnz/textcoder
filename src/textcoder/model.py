import logging
from collections.abc import Mapping
from typing import Any

import torch
import transformers

from textcoder.canonical import CanonicalSequence

_TARGET_PROB_ONE = 32768
_TOP_K = 100


_logger = logging.getLogger(__name__)


def _allocate(weights: torch.Tensor, total: int) -> torch.Tensor:
    """Takes non-negative int64 weights and returns int64 frequencies that sum
    to exactly total, with at least 1 each, by the largest remainder method."""
    shares = weights * (total - len(weights))
    freqs = 1 + shares // weights.sum()
    remainders = shares % weights.sum()
    # ties go to the earlier weight
    _, order = torch.sort(remainders, descending=True, stable=True)
    freqs[order[: total - int(freqs.sum())]] += 1
    return freqs


class LLMArithmeticModel:
    def __init__(
        self,
        hf_model: transformers.PreTrainedModel,
        initial_input: Mapping[str, Any],
        special_token_ids: list[int],
        sequence: CanonicalSequence,
    ):
        self._model = hf_model
        self._input = initial_input
        self._special_token_ids = special_token_ids
        self._sequence = sequence
        self._logits = hf_model(**initial_input).logits[0, -1]
        self._probs_dirty = True
        self._sorted_tok_ids_dirty = True

    @staticmethod
    def _append_tensor(tensor: torch.Tensor, value: Any) -> torch.Tensor:
        tail = torch.tensor([[value]], dtype=tensor.dtype, device=tensor.device)
        return torch.cat((tensor, tail), dim=1)

    @classmethod
    def _append_input_dict(
        cls, input_dict: Mapping[str, Any], token_id: int
    ) -> dict[str, Any]:
        return {
            "input_ids": cls._append_tensor(input_dict["input_ids"], token_id),
            "attention_mask": cls._append_tensor(input_dict["attention_mask"], 1),
        }

    def _recompute_probs(self):
        # filter out special tokens
        filtered_logits = self._logits.cpu().float()
        filtered_logits[self._special_token_ids] = float("-inf")

        # sort logits to allow for efficient searching and apply top K
        # sampling, with a stable sort so tied logits always give one order
        sorted_logits, sorted_tok_ids = torch.sort(
            filtered_logits, descending=True, stable=True
        )
        top_k_tok_ids = sorted_tok_ids[:_TOP_K]

        # filter out tokens that would make the tokenizer parse the text
        # differently than it was generated
        allowed = torch.tensor([self._sequence.allows(int(t)) for t in top_k_tok_ids])
        if not allowed.any():
            raise ValueError("no token can continue the text")
        decimal_probs = torch.softmax(sorted_logits[:_TOP_K][allowed], dim=0)

        # fit probabilities into exactly _TARGET_PROB_ONE integer buckets
        int_weights = torch.round(decimal_probs * 2**40).long()
        self._probs = torch.cumsum(_allocate(int_weights, _TARGET_PROB_ONE), dim=0)
        self._prob_tok_ids = top_k_tok_ids[allowed]
        self._probs_dirty = False

    def _recompute_sorted_tok_ids(self):
        if self._probs_dirty:
            self._recompute_probs()

        # sort token IDs for efficient searching when encoding
        self._sorted_tok_ids, self._sorted_tok_id_indices = torch.sort(
            self._prob_tok_ids
        )
        self._sorted_tok_ids_dirty = False

    def can_end(self) -> bool:
        return self._sequence.can_end()

    def update(self, token_id: int):
        self._sequence.append(token_id)
        self._input = self._append_input_dict(self._input, token_id)
        self._logits = self._model(**self._input).logits[0, -1]
        self._probs_dirty = True
        self._sorted_tok_ids_dirty = True

    def get_sym_range(self, token_id: int) -> tuple[int, int]:
        _logger.info(f"querying probability range for token {token_id}")
        if self._sorted_tok_ids_dirty:
            self._recompute_sorted_tok_ids()
        sorted_idx = torch.searchsorted(self._sorted_tok_ids, token_id)
        if (
            sorted_idx >= len(self._sorted_tok_ids)
            or self._sorted_tok_ids[sorted_idx] != token_id
        ):
            # token_id is not present in tok_ids: this could be because it was
            # eliminated during top-K sampling or truncation, or it's a
            # special token, etc.
            #
            # this can happen when the tokenizer tokenizes a string
            # differently than how we encoded it.
            raise ValueError(f"token id {token_id} not permitted at this time")
        idx = self._sorted_tok_id_indices[sorted_idx]
        low = int(self._probs[idx - 1].item()) if idx > 0 else 0
        high = int(self._probs[idx].item())
        _logger.info(f"token id {token_id} has probability range [{low}, {high})")
        return low, high

    def get_symbol(self, p: int) -> tuple[int, int, int]:
        _logger.info(f"querying token and probability range for probability {p}")
        if self._probs_dirty:
            self._recompute_probs()
        idx = torch.searchsorted(self._probs, p + 1)
        token_id = int(self._prob_tok_ids[idx].item())
        low = int(self._probs[idx - 1].item()) if idx > 0 else 0
        high = int(self._probs[idx].item())
        _logger.info(f"token id {token_id} has probability range [{low}, {high})")
        return token_id, low, high

    def prob_one(self) -> int:
        return _TARGET_PROB_ONE
