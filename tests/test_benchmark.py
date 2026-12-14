import io
import random

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from textcoder.coding import LLMArithmeticCoder

DATA = random.Random(0).randbytes(4)


def roundtrip(coder: LLMArithmeticCoder) -> bytes:
    with io.BytesIO(DATA) as stream:
        text = coder.decode(stream)
    with io.BytesIO() as stream:
        coder.encode(text, stream)
        return stream.getvalue()


def test_roundtrip(benchmark: BenchmarkFixture, pytestconfig: pytest.Config):
    coder = LLMArithmeticCoder(accelerated=pytestconfig.getoption("accelerated"))
    result = benchmark.pedantic(roundtrip, args=(coder,), rounds=5, warmup_rounds=1)
    assert result == DATA
