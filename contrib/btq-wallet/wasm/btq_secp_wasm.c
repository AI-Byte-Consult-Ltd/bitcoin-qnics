/* Bitcoin Quantum wallet: secp256k1 for moving coins from old Bitcoin
 * addresses (1..., 3..., bc1q..., bc1p...) to a quantum address.
 * Single compilation unit around Bitcoin Core's vendored, unmodified
 * libsecp256k1 (src/secp256k1): static context only, no malloc, no randomness
 * needed for ECDSA (RFC 6979); Schnorr aux randomness supplied by the caller. */
#include <stddef.h>
#include <stdint.h>

void *memcpy(void *dst, const void *src, size_t n);
void *memset(void *dst, int c, size_t n);
void *malloc(size_t n) { (void)n; return 0; }
void free(void *p) { (void)p; }
void abort(void) { __builtin_trap(); }
#include <stdio.h>
FILE *stderr = 0;
int printf(const char *fmt, ...) { (void)fmt; return 0; }
int fprintf(FILE *f, const char *fmt, ...) { (void)f; (void)fmt; return 0; }

#define ENABLE_MODULE_EXTRAKEYS 1
#define ENABLE_MODULE_SCHNORRSIG 1
#define ECMULT_WINDOW_SIZE 2
#define COMB_BLOCKS 11
#define COMB_TEETH 6
#include "../../../src/secp256k1/src/secp256k1.c"
#include "../../../src/secp256k1/include/secp256k1_preallocated.h"
#include "../../../src/secp256k1/src/precomputed_ecmult.c"
#include "../../../src/secp256k1/src/precomputed_ecmult_gen.c"

/* Signing needs a real context (the static one only verifies): preallocated, no malloc. */
static unsigned char s_ctx_mem[1024] __attribute__((aligned(16)));
static secp256k1_context *s_ctx;
static secp256k1_context *ctx(void)
{
    if (!s_ctx && secp256k1_context_preallocated_size(SECP256K1_CONTEXT_NONE) <= sizeof(s_ctx_mem)) {
        s_ctx = secp256k1_context_preallocated_create(s_ctx_mem, SECP256K1_CONTEXT_NONE);
    }
    return s_ctx;
}

static unsigned char s_key[32];    /* secret key (in), wiped after use */
static unsigned char s_msg[32];    /* message hash / tweak (in) */
static unsigned char s_aux[32];    /* Schnorr aux randomness (in) */
static unsigned char s_out[80];    /* public key, signature (out) */
static size_t s_outlen;

#define EXPORT(name) __attribute__((export_name(#name)))
EXPORT(secp_key_ptr) unsigned char *secp_key_ptr(void) { return s_key; }
EXPORT(secp_msg_ptr) unsigned char *secp_msg_ptr(void) { return s_msg; }
EXPORT(secp_aux_ptr) unsigned char *secp_aux_ptr(void) { return s_aux; }
EXPORT(secp_out_ptr) unsigned char *secp_out_ptr(void) { return s_out; }
EXPORT(secp_out_len) int secp_out_len(void) { return (int)s_outlen; }
EXPORT(secp_wipe) void secp_wipe(void) { memset(s_key, 0, 32); memset(s_aux, 0, 32); }

/* Public key of s_key: 33 bytes compressed or 65 uncompressed. 1 = ok. */
EXPORT(secp_pubkey) int secp_pubkey(int compressed)
{
    if (!ctx()) return 0;
    secp256k1_pubkey pk;
    s_outlen = sizeof(s_out);
    if (!secp256k1_ec_pubkey_create(ctx(), &pk, s_key)) return 0;
    return secp256k1_ec_pubkey_serialize(ctx(), s_out, &s_outlen, &pk,
                                         compressed ? SECP256K1_EC_COMPRESSED : SECP256K1_EC_UNCOMPRESSED);
}

/* s_key = s_key + s_msg (mod n): BIP32 child key. 1 = ok. */
EXPORT(secp_tweak_add) int secp_tweak_add(void)
{
    if (!ctx()) return 0;
    return secp256k1_ec_seckey_tweak_add(ctx(), s_key, s_msg);
}

/* 1 if s_key is a valid secret key. */
EXPORT(secp_seckey_ok) int secp_seckey_ok(void)
{
    if (!ctx()) return 0;
    return secp256k1_ec_seckey_verify(ctx(), s_key);
}

/* DER ECDSA signature (low-S) of hash s_msg with s_key into s_out. 1 = ok. */
EXPORT(secp_ecdsa_sign) int secp_ecdsa_sign(void)
{
    secp256k1_ecdsa_signature sig;
    int ok;
    if (!ctx()) return 0;
    ok = secp256k1_ecdsa_sign(ctx(), &sig, s_msg, s_key, NULL, NULL);
    s_outlen = sizeof(s_out);
    if (ok) ok = secp256k1_ecdsa_signature_serialize_der(ctx(), s_out, &s_outlen, &sig);
    return ok;
}

/* x-only public key (32 bytes) of s_key into s_out. 1 = ok. */
EXPORT(secp_xonly) int secp_xonly(void)
{
    secp256k1_keypair kp;
    secp256k1_xonly_pubkey x;
    if (!ctx()) return 0;
    if (!secp256k1_keypair_create(ctx(), &kp, s_key)) return 0;
    if (!secp256k1_keypair_xonly_pub(ctx(), &x, NULL, &kp)) return 0;
    s_outlen = 32;
    return secp256k1_xonly_pubkey_serialize(ctx(), s_out, &x);
}

/* BIP341 key-path signature. On entry: s_key = internal secret key, s_out[0..32) =
 * TapTweak hash (computed by the caller), s_msg = signature hash, s_aux = aux
 * randomness. The key pair is tweaked and the 64-byte signature written to s_out. */
EXPORT(secp_schnorr_sign_tweaked) int secp_schnorr_sign_tweaked(void)
{
    secp256k1_keypair kp;
    unsigned char tweak[32];
    int ok;
    if (!ctx()) return 0;
    memcpy(tweak, s_out, 32);
    ok = secp256k1_keypair_create(ctx(), &kp, s_key);
    if (ok) ok = secp256k1_keypair_xonly_tweak_add(ctx(), &kp, tweak);
    if (ok) ok = secp256k1_schnorrsig_sign32(ctx(), s_out, s_msg, &kp, s_aux);
    s_outlen = 64;
    memset(&kp, 0, sizeof(kp));
    return ok;
}
