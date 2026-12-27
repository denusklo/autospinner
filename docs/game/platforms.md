# The same reading and the same plan on every machine (work order 134, issue #85)

**Status:** built and replay-tested on two machines (Windows x64 with 16 logical CPUs, macOS arm64 with 12). **NOT proven on the phone** (no phone was used; the phone tools run on the Windows machine as before).

A result that depends on the machine is a fault of its own: the tools can run on one computer today and on another tomorrow. This file says what was machine dependent, what is fixed, and what still differs. Numbers and tables: the report of work order 134.

## The solver: the split and the threads

- `phone/parallel.js` deals the search into shards. The number of shards (the **split**) decides the plan: the beam of a shard is the beam divided by the split, and a shard gets its share of the work budget.
- Before order 134 the split was `CPU cores - 1`. The same board gave another plan on a machine with another number of cores.
- Now the split is a constant: **15** (the value of the development machine: a search that stops by work gives there the plan of before; all 107 cached solver outputs are equal, the work counts too). `--workers N` of `autospin.js` sets another split (`--workers 1` = the sequential solver). The line `[TOS] WORKERS=15` shows the split.
- The **threads** (how many shards run at the same time) come from the machine: `cores - 1`, at most the split. `--threads N` sets them. They change the speed only. The results are merged in shard order, not in the order in which the workers end.
- The conversion search (`--rearrange` with `--convert`, a hand run of the relic plan; `turn.py`, `spin.sh` and the bridge do not use it) took the first worker that ANSWERED with a satisfying candidate: a race. Now it commits the candidates in list order (`commitInOrder`), so its answer is the answer of the sequential function on every machine. **On the development machine this answer can differ from the one of before** (when a later candidate answered first), and a call can take longer: a satisfying candidate waits for every candidate before it. Measured: the report of work order 134, round 2.
- Proof: `phone/test-split-134.js` (2, 6, 10 and 16 threads give the same plan and the same work counts).
- A worker thread has its own copy of `algorithm.js`. So each setting of the process (the shield rule, the batches in which 2消 counts, the kept rune types of `--keep`, the wish of `--prefer`, the demands of a shield (`--type-runes`, `--equal-groups`, `--most-combos`) and their prices) goes to it in `workerData`, at both places of `parallel.js` that start a worker. Without it the search counts otherwise in its workers, and no error comes. Proof: `phone/test-two-match-workers.js`.
- **Still machine dependent: a time limit.** A search that stops by time (`--search-ms` above 0; the default of the tools is 8000 ms) holds what the machine reached in that time. A faster or less busy machine can reach a later step and give another plan. The thread count counts here too: all shards get one absolute deadline, and with fewer threads than shards (fewer than 16 logical CPUs) the shards run in waves, so a late shard has less of the time or none. A search that stops by work (`--search-ms=0`, `--search-states N`) is the same everywhere.

## The readers: the enlarged half-size frame

- The fast capture gives a half-size frame (540x1170). The readers enlarge it to 1080x2340 with a cubic resize of OpenCV, cut crops, hash them (saved answers, the OCR cache) and read them.
- The OpenCV builds for x86-64 and for arm64 (the same version) give other pixels for that call: on 142 recorded frames, 87 differ, each in 0 to 3 of 7.6 million values, by 1. One other value changes a crop hash: a saved answer is not found.
- `phone/tools/native_frame.py` gives the pixels of the x86-64 build on every machine. It uses OpenCV when OpenCV of the machine gives the reference pixels for a probe, else an exact computation with numpy (about 20 times slower). Seven call sites use it (`rune_data.frame`, `turn.scan`, `screen.inspect`, `special_cells.upscale`, `heart_run.read_gauge`, `helper`, the fake phone).
- Proof: `phone/tools/test_native_frame.py`.
- **Still machine dependent: every other resize and the HSV conversion.** Measured on 33 recorded pictures (x86-64 against arm64): a cubic or linear resize to another size differs in every picture (1 to 4 % of the values, by 1), an area resize with a ratio that is not a whole number in 30 of 33 (0.1 %), `COLOR_BGR2HSV` in 19 of 33 (0.09 %). The area resize by exactly 2, grey, LAB, a Gaussian blur and the PNG encoder are equal. A reader that compares such pixels with a limit can decide otherwise next to the limit; no such case is known in the recorded data except the ones in the report.

## The test caches

- The keys of the solver caches do not hold the CPU count any more, hold the major version of Node only, ignore the line ends of every text file (decided by the content, not by a list of suffixes) and hold no path separator of the machine.
- Line ends are made equal in the hash and not by `.gitattributes`: an attribute changes a file only at its next checkout and does not reach a file that a test writes.
- `freeze_live.py` decodes the solver log as UTF-8 (before: with the locale of the machine).
