@echo off
rem Settings shared by all scripts. Edit with Notepad if needed.
rem DATA: where the blockchain is stored (default: the "data" folder next to these files).
set DATA=%~dp0data
rem PRUNE: 10000 keeps only the newest ~10 GB of blocks (about 20 GB in total).
rem Set PRUNE=0 for a full archive node (about 750 GB, needs a big disk).
set PRUNE=10000
rem DBCACHE: memory for the coin database in MB. 4000 is fine with 8 GB of RAM;
rem more speeds up step 1 a lot (e.g. 16000 with 32 GB of RAM).
set DBCACHE=4000
if "%PRUNE%"=="0" (set PRUNEARG=) else (set PRUNEARG=-prune=%PRUNE%)
