# Bitcoin Quantum test network package for Windows

Scripts and a Russian guide (`README-RU.txt`) for mining the Bitcoin Quantum
test network (`-chain=btqtest`) on a Windows laptop CPU.

Build (cross-compiled on Ubuntu 24.04 with `g++-mingw-w64-x86-64-posix`):

    make -C depends HOST=x86_64-w64-mingw32 NO_QT=1 NO_ZMQ=1 NO_USDT=1 NO_IPC=1 -j4
    cmake -B build-win --toolchain depends/x86_64-w64-mingw32/toolchain.cmake \
      -DBUILD_GUI=OFF -DBUILD_TESTS=OFF -DBUILD_BENCH=OFF -DBUILD_FUZZ_BINARY=OFF
    cmake --build build-win -j4
    x86_64-w64-mingw32-strip build-win/bin/bitcoind.exe build-win/bin/bitcoin-cli.exe

Package: `bitcoind.exe`, `bitcoin-cli.exe`, `COPYING` and the files of this folder.
