# Vendored mldsa-native (ML-DSA, FIPS 204)

Source: https://github.com/pq-code-package/mldsa-native, tag `v2.1.0`
(commit `c9999d77599a9f0f0281ad745ad59a83f177b22c`), directory `mldsa/`.
Only the portable C sources are vendored (no assembly / native backends).
Licence: Apache-2.0 OR ISC OR MIT (see `LICENSE`).

Files are unmodified copies, except `btq_mldsa_config.h` (copy of upstream
`mldsa/mldsa_native_config.h` with the changes listed at its top). The build
compiles `mldsa_native.c` as one unit with `MLD_CONFIG_FILE` pointing at
`btq_mldsa_config.h`. Do not edit the vendored files: update by re-copying a
new upstream release.

Used by `src/crypto/mldsa44.{h,cpp}`.
