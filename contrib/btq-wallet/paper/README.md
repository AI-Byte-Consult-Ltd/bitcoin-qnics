# Bitcoin Quantum origami paper wallet

`btq-paper-wallet.html` is a single offline page. It makes a new key (or takes an
existing one), and prints two A4 sheets (or one: the square with small folding
diagrams under it), in colour or black-and-white outlines (saves toner):

1. a 200 mm square to cut out, with fold lines. Folded, it becomes an animal
   (cat, fox, dog, bear, pig, koala, kangaroo). The 24 secret words and the key end up **inside**
   the figure, under at least two layers of paper on each side; the QR code of the
   receive address ends up **outside**, on the back of the figure;
2. the folding steps and the address (no secrets).

The words are the 32-byte ML-DSA-44 key written with the BIP39 English word list
and checksum. They are not run through BIP39's PBKDF2, so they do not open Bitcoin
wallets, and a Bitcoin seed phrase does not open a BTQ wallet. The web wallet
(`../web`) restores a wallet from these 24 words or from the 64-character key.

Nothing leaves the page: no network requests, the key is not stored. Print on a
printer without job memory or cloud upload, 100 % scale.

## Files

- `paper.html`, `paper.js`: the page; `qr.js`: QR encoder (byte mode, versions 1-10).
- `origami/`: flat-fold simulator (`fold.js`), the animals (`models.js`), and
  `gen.js`, which folds each model, finds where side A (the printed side) is
  hidden or visible, and writes `origami.json`: fold lines, the secret box (hidden
  by >= 2 sheets on both sides), the QR placement (largest upright square on one
  flat face of the back), and face decorations.
- `english.txt`: BIP39 English word list (checked by sha256 in `build.sh`).
- `build.sh`: builds `btq-paper-wallet.html` (embeds the WASM, the words, the models).
- `test-paper.js`: checks the words (BIP39 test vector), the address (same as the
  node's), that the secret box is hidden, and folds each printed sheet virtually to
  read the QR on the back (with the optional `jsqr` and `pngjs` packages).

```
./build.sh && node test-paper.js
```

Adding an animal: write its folds in `origami/models.js` (simple straight folds,
`fold(model, pointThatMoves, lineA, lineB, {dir, layers, label})`), its colour and
face in `origami/gen.js`, rebuild and run the tests. The virtual fold previews are
written to the temp directory.
