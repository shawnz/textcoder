import bisect
import itertools
import logging
from abc import ABC, abstractmethod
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


class ArithmeticModel(ABC):
    """A probability table over symbols, as integer frequencies that sum to
    prob_one."""

    @abstractmethod
    def prob_one(self) -> int: ...

    @abstractmethod
    def get_sym_range(self, symbol: int, /) -> tuple[int, int]: ...

    @abstractmethod
    def get_symbol(self, p: int, /) -> tuple[int, int, int]: ...


class LLMArithmeticModel(ArithmeticModel):
    def __init__(
        self,
        hf_model: transformers.PreTrainedModel,
        initial_input: Mapping[str, Any],
        special_token_ids: list[int],
        sequence: CanonicalSequence,
    ):
        self._model = hf_model
        self._cache = None
        self._special_token_ids = torch.tensor(
            special_token_ids, device=hf_model.device
        )
        self._sequence = sequence
        self._logits = self._run_model(initial_input["input_ids"])
        self._probs_dirty = True
        self._prob_tok_indices_dirty = True

    @torch.inference_mode()
    def _run_model(self, input_ids: torch.Tensor) -> torch.Tensor:
        """Takes the input IDs that follow the cached ones and returns the
        logits for the next token."""
        output = self._model(
            input_ids=input_ids, cache=self._cache, use_cache=True, logits_to_keep=1
        )
        self._cache = output.cache
        return output.logits[0, -1]

    @torch.inference_mode()
    def _recompute_probs(self):
        # filter out special tokens
        filtered_logits = self._logits
        filtered_logits[self._special_token_ids] = float("-inf")

        # sort logits on the model's device and apply top K sampling, with a stable
        # sort so tokens with equal logits always come in the same order. the rest
        # of the table is small, so build it on the CPU to avoid copying it back
        sorted_logits, sorted_tok_ids = torch.sort(
            filtered_logits, descending=True, stable=True
        )
        top_k_logits = sorted_logits[:_TOP_K].tolist()
        top_k_tok_ids = sorted_tok_ids[:_TOP_K].tolist()

        # filter out tokens that would make the tokenizer parse the text
        # differently than it was generated
        allowed = [
            (tok_id, logit)
            for tok_id, logit in zip(top_k_tok_ids, top_k_logits, strict=True)
            if self._sequence.allows(tok_id)
        ]
        if not allowed:
            raise ValueError("no token can continue the text")
        self._prob_tok_ids = [tok_id for tok_id, _ in allowed]
        decimal_probs = torch.softmax(torch.tensor([lg for _, lg in allowed]), dim=0)

        # fit probabilities into exactly _TARGET_PROB_ONE integer buckets
        int_weights = torch.round(decimal_probs * 2**40).long()
        freqs = _allocate(int_weights, _TARGET_PROB_ONE).tolist()
        self._probs = list(itertools.accumulate(freqs))
        self._probs_dirty = False

    def _recompute_prob_tok_indices(self):
        if self._probs_dirty:
            self._recompute_probs()

        # index token IDs for efficient searching when encoding
        self._prob_tok_indices = {t: i for i, t in enumerate(self._prob_tok_ids)}
        self._prob_tok_indices_dirty = False

    def can_end(self) -> bool:
        return self._sequence.can_end()

    def update(self, token_id: int):
        self._sequence.append(token_id)
        input_ids = torch.tensor([[token_id]], device=self._model.device)
        self._logits = self._run_model(input_ids)
        self._probs_dirty = True
        self._prob_tok_indices_dirty = True

    def get_sym_range(self, token_id: int) -> tuple[int, int]:
        _logger.info(f"querying probability range for token {token_id}")
        if self._prob_tok_indices_dirty:
            self._recompute_prob_tok_indices()
        idx = self._prob_tok_indices.get(token_id)
        if idx is None:
            # token_id is not present in tok_ids: this could be because it was
            # eliminated during top-K sampling or truncation, or it's a
            # special token, etc.
            #
            # this can happen when the tokenizer tokenizes a string
            # differently than how we encoded it.
            raise ValueError(f"token id {token_id} not permitted at this time")
        low = self._probs[idx - 1] if idx > 0 else 0
        high = self._probs[idx]
        _logger.info(f"token id {token_id} has probability range [{low}, {high})")
        return low, high

    def get_symbol(self, p: int) -> tuple[int, int, int]:
        _logger.info(f"querying token and probability range for probability {p}")
        if self._probs_dirty:
            self._recompute_probs()
        idx = bisect.bisect_right(self._probs, p)
        token_id = self._prob_tok_ids[idx]
        low = self._probs[idx - 1] if idx > 0 else 0
        high = self._probs[idx]
        _logger.info(f"token id {token_id} has probability range [{low}, {high})")
        return token_id, low, high

    def prob_one(self) -> int:
        return _TARGET_PROB_ONE
