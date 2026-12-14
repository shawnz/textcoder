import bisect
import io
import itertools
import random
from collections.abc import Callable

import pytest

from textcoder.arithmetic_decoder import ArithmeticDecoder
from textcoder.arithmetic_encoder import ArithmeticEncoder
from textcoder.foio import FOBitInputStream, FOBitOutputStream
from textcoder.model import ArithmeticModel

MAX_PROB_ONE = 32768
SEEDS = range(300)


class TableModel(ArithmeticModel):
    def __init__(self, freqs: list[int]):
        self._cum = list(itertools.accumulate(freqs, initial=0))

    def prob_one(self) -> int:
        return self._cum[-1]

    def get_sym_range(self, symbol: int) -> tuple[int, int]:
        return self._cum[symbol], self._cum[symbol + 1]

    def get_symbol(self, p: int) -> tuple[int, int, int]:
        symbol = bisect.bisect_right(self._cum, p) - 1
        return symbol, self._cum[symbol], self._cum[symbol + 1]

    def num_symbols(self) -> int:
        return len(self._cum) - 1


def split(rng: random.Random, total: int, n: int) -> list[int]:
    cuts = sorted(rng.sample(range(1, total), n - 1))
    return [b - a for a, b in itertools.pairwise([0, *cuts, total])]


def random_freqs(rng: random.Random) -> list[int]:
    if rng.random() < 0.15:
        return [rng.randint(1, MAX_PROB_ONE)]
    n = rng.randint(2, 1000)
    total = rng.randint(2 * n + 2, MAX_PROB_ONE)
    if rng.random() < 0.2:
        dominant = rng.randint(total // 2 + 1, total - (n - 1))
        freqs = split(rng, total - dominant, n - 1)
        freqs.insert(rng.randrange(n), dominant)
        return freqs
    return split(rng, total, n)


def top_heavy_freqs(rng: random.Random) -> list[int]:
    if rng.random() < 0.15:
        return [rng.randint(1, MAX_PROB_ONE)]
    n = rng.randint(2, 100)
    total = rng.randint(2 * n + 2, MAX_PROB_ONE)
    dominant = rng.randint(total // 2 + 1, total - (n - 1))
    return [*split(rng, total - dominant, n - 1), dominant]


class TableSteps:
    def __init__(
        self, rng: random.Random, make_freqs: Callable[[random.Random], list[int]]
    ):
        self._rng = rng
        self._make_freqs = make_freqs
        self._models: list[TableModel] = []

    def __getitem__(self, step: int) -> TableModel:
        while len(self._models) <= step:
            self._models.append(TableModel(self._make_freqs(self._rng)))
        return self._models[step]


def encode(steps: TableSteps | list[TableModel], symbols: list[int]) -> bytes:
    with io.BytesIO() as output_stream:
        outbits = FOBitOutputStream(output_stream)
        encoder = ArithmeticEncoder(outbits)
        for step, symbol in enumerate(symbols):
            encoder.encode(steps[step], symbol, True)
        encoder.end()
        outbits.end()
        return output_stream.getvalue()


def decode(steps: TableSteps | list[TableModel], data: bytes) -> list[int]:
    decoder = ArithmeticDecoder(FOBitInputStream(io.BytesIO(data)))
    symbols = []
    while (symbol := decoder.decode(steps[len(symbols)], True)) >= 0:
        symbols.append(symbol)
    return symbols


def random_symbols(rng: random.Random, steps: TableSteps) -> list[int]:
    symbols = []
    for step in range(rng.randint(0, 40)):
        model = steps[step]
        symbols.append(
            rng.choices(
                range(model.num_symbols()),
                weights=[
                    model.get_sym_range(s)[1] - model.get_sym_range(s)[0]
                    for s in range(model.num_symbols())
                ],
            )[0]
        )
    return symbols


@pytest.mark.parametrize("make_freqs", [random_freqs, top_heavy_freqs])
@pytest.mark.parametrize("seed", SEEDS)
def test_bytes_to_symbols_to_bytes(
    seed: int, make_freqs: Callable[[random.Random], list[int]]
):
    rng = random.Random(seed)
    steps = TableSteps(rng, make_freqs)
    data = rng.randbytes(rng.randint(0, 32))
    assert encode(steps, decode(steps, data)) == data


@pytest.mark.parametrize("make_freqs", [random_freqs, top_heavy_freqs])
@pytest.mark.parametrize("seed", SEEDS)
def test_symbols_to_bytes_to_symbols(
    seed: int, make_freqs: Callable[[random.Random], list[int]]
):
    rng = random.Random(seed)
    steps = TableSteps(rng, make_freqs)
    symbols = random_symbols(rng, steps)
    assert decode(steps, encode(steps, symbols)) == symbols


def test_top_symbol_differs_from_empty_input():
    steps = [TableModel([1000, 31768])]
    assert encode(steps, [1]) != encode(steps, [])
