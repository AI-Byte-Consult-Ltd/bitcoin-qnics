/* Bitcoin Quantum wallet: ML-DSA-44 (FIPS 204) for the browser.
 * Single compilation unit around the vendored, unmodified mldsa-native
 * (src/crypto/mldsa). Same parameters and context string as the node
 * (src/crypto/mldsa44.cpp): pure ML-DSA, ctx "BitcoinQuantum/tx/v1",
 * randomness supplied by the caller (crypto.getRandomValues). */
#include <stddef.h>
#include <stdint.h>

void *memcpy(void *dst, const void *src, size_t n)
{
    unsigned char *d = dst; const unsigned char *s = src;
    while (n--) *d++ = *s++;
    return dst;
}
void *memmove(void *dst, const void *src, size_t n)
{
    unsigned char *d = dst; const unsigned char *s = src;
    if (d < s) { while (n--) *d++ = *s++; } else { d += n; s += n; while (n--) *--d = *--s; }
    return dst;
}
void *memset(void *dst, int c, size_t n)
{
    volatile unsigned char *d = dst;
    while (n--) *d++ = (unsigned char)c;
    return dst;
}
int memcmp(const void *a, const void *b, size_t n)
{
    const unsigned char *x = a, *y = b;
    for (; n; --n, ++x, ++y) if (*x != *y) return *x - *y;
    return 0;
}

#define MLD_CONFIG_FILE "btq_mldsa_config.h"
#include "mldsa_native.c"

#define CTX "BitcoinQuantum/tx/v1"

static uint8_t g_seed[32];
static uint8_t g_rnd[32];
static uint8_t g_msg[64];
static uint8_t g_pk[1312];
static uint8_t g_sk[2560];
static uint8_t g_sig[2420];

#define EXPORT(name) __attribute__((export_name(#name)))
EXPORT(seed_ptr) uint8_t *seed_ptr(void) { return g_seed; }
EXPORT(rnd_ptr) uint8_t *rnd_ptr(void) { return g_rnd; }
EXPORT(msg_ptr) uint8_t *msg_ptr(void) { return g_msg; }
EXPORT(pk_ptr) uint8_t *pk_ptr(void) { return g_pk; }
EXPORT(sig_ptr) uint8_t *sig_ptr(void) { return g_sig; }

/* Derive the key pair from g_seed into g_pk / g_sk. 0 = ok. */
EXPORT(keypair) int keypair(void)
{
    return btq_mldsa_keypair_internal(g_pk, g_sk, g_seed);
}

/* Sign g_msg[0..msglen) with the key derived from g_seed and g_rnd. Wipes the secret key. */
EXPORT(sign) int sign(int msglen)
{
    uint8_t pre[2 + sizeof(CTX) - 1];
    int r;
    if (msglen < 0 || msglen > (int)sizeof(g_msg)) return -1;
    pre[0] = 0x00;
    pre[1] = (uint8_t)(sizeof(CTX) - 1);
    memcpy(pre + 2, CTX, sizeof(CTX) - 1);
    r = btq_mldsa_keypair_internal(g_pk, g_sk, g_seed);
    if (r == 0) r = btq_mldsa_signature_internal(g_sig, g_msg, (size_t)msglen, pre, sizeof(pre), g_rnd, g_sk, 0);
    memset(g_sk, 0, sizeof(g_sk));
    return r;
}

/* Verify g_sig over g_msg[0..msglen) with g_pk. 0 = valid. */
EXPORT(verify) int verify(int msglen)
{
    if (msglen < 0 || msglen > (int)sizeof(g_msg)) return -1;
    return btq_mldsa_verify(g_sig, g_msg, (size_t)msglen, (const uint8_t *)CTX, sizeof(CTX) - 1, g_pk);
}
