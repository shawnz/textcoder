import random

import pytest
import torch

from textcoder.model import _allocate

MAX_PROB_ONE = 32768
SEEDS = range(300)


def test_allocate_largest_remainders():
    weights = torch.tensor([600, 300, 100])
    assert _allocate(weights, 16).tolist() == [9, 5, 2]


def test_allocate_ties_go_to_earlier_weight():
    weights = torch.tensor([1, 1])
    assert _allocate(weights, 5).tolist() == [3, 2]


@pytest.mark.parametrize("seed", SEEDS)
def test_allocate_sums_to_total(seed: int):
    rng = random.Random(seed)
    weights = torch.tensor([rng.randint(0, 2**40) for _ in range(rng.randint(1, 100))])
    weights[0] = max(int(weights[0]), 1)
    freqs = _allocate(weights, MAX_PROB_ONE)
    assert int(freqs.sum()) == MAX_PROB_ONE
    assert int(freqs.min()) >= 1
    shares = weights / weights.sum() * (MAX_PROB_ONE - len(weights))
    assert torch.all((freqs - 1 - shares).abs() < 1)
