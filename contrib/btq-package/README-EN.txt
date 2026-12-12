Bitcoin Qnics (BQN) node: installation guide
==============================================

Bitcoin Qnics is a hard fork of Bitcoin at block 979 500 by AI Byte Consult Ltd.
- Every Bitcoin balance at block 979 499 exists 1:1 on Bitcoin Qnics.
  Old addresses (1..., 3..., bc1q..., bc1p...) stay spendable with their old keys.
- From block 979 500 the chain has its own rules: replay protection
  (SIGHASH_FORKID), difficulty adjusted every block, and quantum-resistant
  ML-DSA-44 (NIST FIPS 204) signatures on bqn1z... addresses.
- Proof of work: SHA-256 until block 979 649; from block 979 650 RandomX,
  a CPU algorithm (ASICs and GPUs give no edge). Block reward 3.125 BQN.
- Explorer: https://explorer.aibyteconsult.com/

This package contains the node (bitcoind), its command-line tool (bitcoin-cli),
the web wallet and scripts for Windows (.bat) or Linux (.sh).
Independent fork, not affiliated with Bitcoin Core. MIT licence (COPYING).


Requirements
------------
- Windows 10/11 64-bit, or Linux x86-64 (Ubuntu 24.04 tested; needs libsqlite3).
- 8 GB RAM or more. Disk: about 25 GB in the default (pruned) mode,
  about 750 GB for a full archive node.
- A stable internet connection for step 1 (roughly 650 GB is downloaded once,
  even in pruned mode). Not over a metered mobile connection.


Step 0. Unpack
--------------
Unpack the archive into a folder, e.g. C:\BitcoinQuantum or ~/bitcoin-quantum.
Nothing is installed system-wide. The blockchain goes into the "data" folder next
to the scripts; change DATA, PRUNE or DBCACHE in settings.bat / settings.sh.
Windows may say "Windows protected your PC" because the program is not signed:
click "More info", then "Run anyway".


Step 1. Download Bitcoin's history (once, 10-30 hours)
------------------------------------------------------
Windows: 1-sync-bitcoin-history.bat     Linux: ./1-sync-bitcoin-history.sh
The node downloads blocks up to 979 499 from the ordinary Bitcoin network and
verifies them. It stops at the fork parent on its own. Check progress with
progress.bat / ./progress.sh: step 1 is done when "blocks" is 979499 and does
not grow. Then stop the node (Ctrl+C, close the window, or stop-node).
You can pause and continue any time.


Step 2. Run the Bitcoin Qnics node
------------------------------------
Windows: 2-start-node.bat               Linux: ./2-start-node.sh
The node connects only to the Bitcoin Qnics peers listed in peers.txt.
IMPORTANT: right now the public Bitcoin Qnics network is not open yet, so
peers.txt is empty and the node runs alone. The peer list will be published on
https://explorer.aibyteconsult.com/ when the network opens. Put the addresses
into peers.txt (one per line, port 8433) and restart the node.


Step 3. Mining (optional)
-------------------------
Windows: 3-mine.bat                     Linux: ./3-mine.sh [threads]
(Default: all CPU cores but one.)
CPU mining for testing and small setups. The first run creates your quantum key
in quantum-key.json; rewards go to its bqn1z... address and are spendable after
100 blocks. quantum-key.json is real money: back it up offline, never share it.
Without peers the script refuses to mine unless you type SOLO: blocks mined on a
lone node are lost when it joins the network.
Mining uses RandomX on the CPU; SHA-256 ASIC miners do not work on Bitcoin Qnics.
Pool software needs RandomX support and the standard getblocktemplate /
submitblock RPCs of the node (RPC port 8432).
Use a bqn1z... address for payouts.
Quantum addresses start with bqn1z. The same address written the older,
Bitcoin-style way (bc1z...) is still accepted everywhere: same key, same coins.

Balance of the mining address: 4-balance.bat / ./4-balance.sh (about 2 minutes),
or look the address up in the explorer.


Step 4. Web wallet
------------------
While the node from step 2 runs, open http://127.0.0.1:8432/btqwallet/
(Windows: 5-wallet.bat opens it). English or Russian, switch at the top.
- Create a wallet: write the 24 words on paper, then set a wallet password.
  The key stays in the browser, encrypted with the password; the node never
  sees it.
- To spend your mining rewards, choose Restore and paste the "seed" value from
  quantum-key.json.
- The 24 words are a Bitcoin Qnics key, not a Bitcoin seed phrase.


Ports and safety
----------------
- RPC/wallet: 8432, only on this computer by default. Do not expose it to the
  internet.
- P2P: 8433 (mainnet). Only needed if you want other nodes to connect to you.
- Never send real Bitcoin (BTC) to a bc1z... address (the older spelling of a
  quantum address): on the Bitcoin network
  such an output is not protected.
- Software status: a new network; no independent security audit yet.
