# RandomX (vendored)

- Upstream: https://github.com/tevador/RandomX
- Version: tag v1.2.3, commit 12f2c2f (2026-07-17)
- Licence: BSD-3-Clause (LICENSE in this folder)
- Copied unchanged: `src/` (without `src/tests/`), `LICENSE`, `README.md`;
  upstream `CMakeLists.txt` kept as `CMakeLists.upstream.txt` for reference only.
- Built by `src/crypto/CMakeLists.txt` (target `btq_randomx`).
- Used by Bitcoin Qnics as the proof of work from `consensus.BTQRandomXHeight`
  (see `src/pow_randomx.cpp`).
