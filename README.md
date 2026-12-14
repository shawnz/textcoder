# Textcoder

Textcoder is a proof-of-concept tool for steganographically encoding secret messages such that they appear as ordinary, unrelated text.

It works by taking the secret message, encrypting it to produce a pseudorandom bit stream, and then using arithmetic coding to decompress that bit stream based on a statistical model derived from an LLM. This produces text which appears to be sampled randomly from the LLM, while actually encoding the secret message in the specific token choices.

For example, the secret message `hello, world!` could be encoded into the following text:

```
% echo 'hello, world!' | textcoder -p 'foobar' > encoded.txt
% cat encoded.txt
"Goodbye 2024! Can't wait to start fresh with a brand new year and a new chance to slay the game in 2025 #NewYearNewMe #ConfidenceIsKey" - @SlayMyGameLife7770 (280 character limit) I just ordered my fave coffee from Dunkin' yesterday but I almost spilled it on my shirt, oh no! #DunkinCoffeePlease #FashionBlunders Life is just trying to keep up with its favorite gamers rn. Wish I could say I'm coding instead of gaming, but when i have to put down my controller for a sec
```

A user with knowledge of the password could then decode the message as follows:

```
% cat encoded.txt | textcoder -d -p 'foobar'
hello, world!
```

## Running the Project

Textcoder is packaged using [uv](https://docs.astral.sh/uv/). To run the project, uv must be installed. After installing uv, clone the repository and execute the `uv sync` command:

```bash
git clone https://github.com/shawnz/textcoder.git
cd textcoder
uv sync
```

Additionally, Textcoder makes use of the [Llama 3.2 1B Instruct](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct) language model. The use of this model requires approval of the Llama 3.2 community license agreement. After approving the license, log in to your Hugging Face account using the `hf` command line interface:

```bash
uv run hf auth login
```

**WARNING**: The Llama 3.2 family of language models does not allow use of the model with the intent of representing the output as being human-generated. This might limit the situations in which you are allowed to use Textcoder. See [this issue](https://github.com/shawnz/textcoder/issues/1) for details.

Finally, you can now run Textcoder using the `uv run textcoder` command. To encode a message, run:

```bash
echo '<message>' | uv run textcoder -p '<password>' > encoded.txt
```

To decode a message, run:

```bash
cat encoded.txt | uv run textcoder -d -p '<password>'
```

## Known Issues

### Conflicting Tokenizations

The Llama tokenizer used in this project sometimes permits multiple possible tokenizations for a given string. As a result, it is sometimes the case that the arithmetic coder produces a series of tokens which don't match the canonical tokenization for that string exactly. In these cases, decoding will fail and you may need to try to run the encoding process again.

To mitigate this, an algorithm suggested by [akoboldfrying on Hacker News](https://news.ycombinator.com/item?id=46597555) is used in which we refuse to pick any tokens that could lead to conflicting tokenizations. Additionally, the encoder will try decoding the output before returning it. This validation step requires extra time and memory usage. To skip validation, use the `-n` (`--no-validate`) parameter.

### Non-Deterministic Behaviour

The Llama model used in this project is not guaranteed to provide completely deterministic behaviour. Due to issues such as floating-point inaccuracy and differing algorithms on different hardware and software versions, it is possible that outputs can change between platforms, or even between successive runs on the same platform. When this happens, the output will not be able to be decoded.

Some steps are taken in this project to use deterministic algorithms when possible, but this doesn't guarantee that different platforms will produce the same outputs. For best results, make sure you are decoding messages on the same platform that they were encoded on.

To help mitigate the impact of hardware differences, consider disabling hardware acceleration using the `-c` (`--cpu`) parameter. However, this will greatly decrease performance.

## Acknowledgements

This project wouldn't have been possible without the work of Matt Timmermans and his [Bijective Arithmetic Coding algorithm](https://web.archive.org/web/20210901195459/http://www3.sympatico.ca/mt0000/biacode/). The bijective arithmetic coding algorithm is necessary to be able to decompress arbitrary bit streams. Matt Timmermans' code was ported to Python with the assistance of Anthropic's Claude 3.5 Sonnet for inclusion in this project. See [the original ported code here](https://github.com/shawnz/textcoder/blob/8c7c438b6b206aced0a806516b91a0b05bf65230/mtimmerm/biacode/src/python/anthropic/biacode.py).

## Similar Projects and Research

- **[Mimic Functions](https://boileri.nic.funet.fi/pub/crypt/old/mimic/mimic.text)**

  This 1990 Tech Report from Peter Wayner is the first to propose this concept of using compression systems in reverse to perform steganography. In the report, Wayner uses Huffman coding, a somewhat less efficient predecessor to arithmetic coding, and instead of LLMs he uses Markov models to provide the statistical model of the stegotext.

- **[Dust: A Censorship-Resistant Internet Transport Protocol](https://github.com/blanu/Dust/blob/master/historical/haskell2014/Dust/README)**

  This 2014 document from Brandon Wiley describes the Dust v2 system, a module that was later integrated into Tor's obfs4proxy, which uses a Huffman coding approach similar to Wayner's in order to steganographically mask internet communications to make them appear as though they were a different protocol.

- **[Neural Linguistic Steganography](https://aclanthology.org/D19-1115.pdf)**

  This 2019 paper from Zachary Ziegler, Yuntian Deng, and Alexander Rush explores the same idea as what is proposed here. They also provide a [web application](https://steganography.live/) and [associated source code](https://github.com/harvardnlp/NeuralSteganography) for their implementation. See also the [Hacker News discussion of the app](https://news.ycombinator.com/item?id=20889881).

  Their project has some key differences from this one. It is able to achieve better efficiency with natural language inputs by compressing the inputs first before decompressing them under a different LLM context. Textcoder does not compress the inputs first. However, Textcoder supports authentication and encryption of the inputs, which their system does not.

- **[Perfectly Secure Steganography Using Minimum Entropy Coupling](https://arxiv.org/pdf/2210.14889)**

  This 2022 paper from Christian Schroeder de Witt, Samuel Sokota, J. Zico Kolter, Jakob Foerster, and Martin Strohmeier describes some possible improvements upon this technique. The paper was [discussed on Hacker News here](https://news.ycombinator.com/item?id=36022598). See also the [Quanta article covering this paper](https://www.quantamagazine.org/secret-messages-can-hide-in-ai-generated-media-20230518/) and the [associated Hacker News discussion of that article](https://news.ycombinator.com/item?id=36004980).

- **Fabrice Bellard's [ts_sms](https://www.bellard.org/ts_sms/) and [ts_zip](https://www.bellard.org/ts_zip/) projects**

  These projects essentially perform the opposite task as this one. In these projects, the arithmetic coder is actually used for compression, as it is designed to be used.

- **[STEALTH: Steganographic Text Encoding Agnostic to Low-Level Tensor Hardware](https://arxiv.org/abs/2611.16928)**

  This 2026 paper from William Fleshman proposes a technique for doing steganographic encoding of secret messages using LLMs in such a way as to make the indeterminism of LLMs less of a problem. It can improve the tolerance of logit mismatches between different hardware, but at the cost of being able to encode less data per token.