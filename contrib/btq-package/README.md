# Bitcoin Quantum English install package

`README-EN.txt` (shipped as `README.txt`), `windows/` and `linux/` scripts, and
`make-package.sh`, which assembles `BitcoinQuantum-win64-en.zip` and
`bitcoin-quantum-linux-x86_64-en.tar.gz` from built binaries plus the web wallet
(`contrib/btq-wallet/web`). Windows binaries: see `contrib/btq-windows/BUILD.md`.

Scripts keep the blockchain in `data/` next to them (settings.bat / settings.sh),
read peers from `peers.txt` (empty until the public network opens), and refuse to
mine without peers unless the user types SOLO.
