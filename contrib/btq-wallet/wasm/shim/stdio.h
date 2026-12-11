#ifndef BTQ_WASM_STDIO_H
#define BTQ_WASM_STDIO_H
/* Freestanding stubs: libsecp256k1 only prints from its error callbacks and debug helpers. */
typedef struct btq_wasm_file FILE;
extern FILE *stderr;
int printf(const char *fmt, ...);
int fprintf(FILE *f, const char *fmt, ...);
#endif
