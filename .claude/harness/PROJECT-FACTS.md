# PROJECT-FACTS: verified facts base (compact)

> Mark facts verified or UNVERIFIED with date. Read only the section that owns the task (CLAUDE.md R1). IDs F1-F12 and P1-P75 are stable: source comments cite them. Details of removed entries: `git show de39f8f:.claude/harness/PROJECT-FACTS.md`. Behavior that code or tests show is not repeated here.

## 1. What This Project Is

Chrome MV3 extension (`content.js`, `algorithm.js`) for the TOS rune simulator, plus `phone/autospin.js` for the real game over adb. File map: CLAUDE.md. Load order `algorithm.js` then `content.js` is checked in `verify.js` (INV manifest).

## 3. Game / DOM Hard Facts

| # | Fact |
|---|---|
| F1 | In code: algorithm.js:163-200 Board.get(x,y) bounds check; history in git. |
| F2 | In code: algorithm.js:1471 DoraSolver comment [Water,Fire,Wood,Light,Dark,Heart]; history in git. |
| F3 | Page has BarCanvas too (unverified). |
| F4 | Animation can make Dark read as Fire. |
| F5 | On misreads suspect 1px sampling first. |
| F6 | In code: content.js:413 setInterval, :441 "}, 16); history in git. |
| F7 | Browser drag needs smooth steps (unverified). |
| F8 | UNVERIFIED, partly resolved: BoardSimulator simulates cascades (algorithm.js:1020 BoardSimulator, firstClearedByType), but real-game skyfall of new runes is unverified. |
| F9 | Spec swaps Water/Fire; convert and test. |
| F10 | Unpublished constants need tuning. |
| F11 | Use BoardSimulator, not MatchFinder. Diagonals unverified. |
| F12 | In code: verify.js:52-66 U3b engineered cascade with derivation comment ("Note for future test authors: gravity moves each..."); history in git. |

## 4. Verification

- Pure logic: run `node verify.js` (exit 0 = pass, includes a runtime budget). Run it after changing `algorithm.js`; add checks for new behavior. A/B comparisons use fixed boards.
- Static recognition checks: `node phone/test-signatures.js`.
- Browser-only (pixel reading accuracy, MouseEvent acceptance, extension UI): give the user a verification guide of at most 3 steps with the expected `[TOS]` output.

## 5. Phone (Android, Real Game) Channel Facts

Real game on the user's rooted phone over USB adb. Demo account only. The model verifies through adb screenshots.

| # | Fact |
|---|---|
| P1 | Target phone: Mi 9T Pro, 1080x2340, rooted. |
| P2 | In code: phone/autospin.js:329 CLASSPATH=/data/local/tmp/maatouch app_process / com.shxyke.MaaTouch.App; history in git. |
| P3 | In code: phone/autospin.js:305,338-339 COLS=[90..990], ROWS=[1330..2050]; history in git. |
| P4 | In code: phone/autospin.js:800-805 captureRaw reads w/h from header via readUInt32LE; history in git. |
| P5 | In code: phone/autospin.js SIGNATURES. Collisions are checked by phone/test-signatures.js. |
| P6 | Sealed columns are positional (observed). |
| P9 | Sealed-cell run-breaking unverified. |
| P7 | Objective check: the in-battle move counter drops by exactly the number of cell moves executed. |
| P8 | MaaTouch has no wait; never kill without forced release. |
| P10 | In code: algorithm.js:1926 TargetPlanner, :3710 solveMaxFirstCombos, :3690 computeMaxFirstCombosBound; history in git. |
| P11 | Shock = instant stop; clear them for damage. |
| P12 | kill -STOP freezes the game for calm reads. |
| P13 | In code: algorithm.js:1341 startCells, :1342 endCells; history in git. |
| P14 | Strict clear-all for sealed runes; real rule unverified. |
| P15 | Fire trail length unverified. |
| P16 | Iced dissolves; frozen cannot but moves. |
| P17 | User supplies the 2-match types. |
| P18 | Sharded beam differs; keep total beam ~16000 for clear-all. |
| P19 | In code: DoraSolver three-tier pick (bestQualified, bestClearAllOnly, best); history in git. |
| P20 | In code: phone/parallel.js:504 solveClearAllParallel; history in git. |
| P21 | CARD_SIGNATURES coverage: Dark 3 samples, Wood/Water inferred, Fire/Light/Heart UNMEASURED; locked card must ABORT drag-from-unknown. |
| P22 | In code: phone/autospin.js:1064 hasEdgeNoClearOverlay, :1103 classifyEdgeHazardBase, :630 MAX_EDGE_HAZARD_DIST, :772 distStr, :602-623 EDGE_HAZARD_SIGNATURES; history in git. |
| P23 | In code: algorithm.js:67 hazardPositions, resolve hazardViolated; history in git. |
| P24 | In code: phone/autospin.js:482 Wood+shield signature; history in git. |
| P25 | Disabled SIGNATURES entries keep their rgb for later comparison. |
| P26 | In code: phone/autospin.js:929 discriminator now r-b (P40), P26 g-b version superseded; history in git. |
| P27 | In code: phone/autospin.js:490; history in git. |
| P28 | Superseded (g-b gate): see P40 and phone/autospin.js classify(). |
| P29 | In code: phone/autospin.js:775-885 hurricane detection (grayPct 0.30-0.65 / saturatedPct comments :884-885); history in git. |
| P30 | Shield: never dissolve a colour's last shielded rune. |
| P31 | In code: algorithm.js:1342 endCells; history in git. |
| P32 | In code: algorithm.js:1424 firstWaveHaveTypes, :1156 reserveViolated, :1220 minRunOf; history in git. |
| P33 | Clear-all plus have uses clear-all path only. |
| P34 | In code: phone/autospin.js:1218 electricBase thresholds; history in git. |
| P35 | In code: phone/autospin.js:1218 electricBase; history in git. |
| P36 | In code: phone/autospin.js:1218 electricBase; history in git. |
| P37 | In code: phone/autospin.js:1020-1021, :1042 hasCurseOverlay; history in git. |
| P38 | In code: algorithm.js:72 CURSE_BASE, :75 isShielded bound, :1202 curseViolated; history in git. |
| P39 | Superseded (g-b cutoff): see P40. |
| P40 | In code: phone/autospin.js:499-501, :509-510, :929; history in git. |
| P41 | Use --force-partial-* when not a TTY. |
| P42 | In code: algorithm.js:1194 firstAttrCombos; history in git. |
| P43 | In code: phone/autospin.js:1030 HEART_CORNER_RGB, :1042 hasCurseOverlay; history in git. |
| P44 | In code: phone/autospin.js:536; history in git. |
| P45 | Iced detection is disabled. |
| P46 | Convert strips status (unverified). |
| P47 | In code: algorithm.js:1401 wantGroupType; history in git. |
| P48 | invariant: all "owed" counts use the original board; "drags conserve runes" comment must not be assumed. |
| P49 | In code: phone/autospin.js:1439-1450 quick param; history in git. |
| P50 | Rearrange: free swaps, one cascade at timeout. |
| P51 | In code: algorithm.js:3014 decomposeRearrangement; history in git. |
| P52 | In code: algorithm.js:3092 RearrangeCoveragePlanner, :3115 300000, :3068 tileComponent, :3084; history in git. |
| P53 | Prefer N+ with --convert. |
| P58 | In code: phone/autospin.js:822 capturePng, :1826 saveNamedScreenshot, :2156 flag; history in git. |
| P59 | In code: algorithm.js:3561 solveRearrangeConvertAware, computeMaxFirstRunesBound exported :3753; history in git. |
| P57 | In code: phone/parallel.js:326 solveRearrangeConvertAwareParallel, :245 shared evaluator, :299 pool; history in git. |
| P56 | In code: algorithm.js:3561 solveRearrangeConvertAware, enumerateConversionCandidates/buildConvertedBoard exported :3753; history in git. |
| P55 | In code: algorithm.js:2699 enumerateCandidateFirstDrags, :3014; history in git. |
| P56 | In code: phone/autospin.js:545; history in git. |
| P60 | In code: algorithm.js:1363 avoidEndCells; history in git. |
| P61 | In code: phone/autospin.js:671 Heart briar+thorn (60,15,20); history in git. |
| P62 | Accumulate calibration across boards. |
| P63 | Briar thorn pairs are ambiguous; use --briar-base. Pair distances are checked by phone/test-signatures.js. |
| P64 | Use --cell for disguised runes. |
| P65 | In code: phone/autospin.js:618; history in git. |
| P66 | Shield-under-hazard detector calibrated on one sample. |
| P67 | In code: phone/autospin.js:945-964 hasNoSolvableOverlay (brownPct leg removed comment :964); history in git. |
| P68 | Disable suspect frozen entry on next incident. |
| P69 | Tie-break by region probe. |
| P71 | Rim probe has known blind spots. |
| P70 | check.html layout not visually verified. |
| P72 | Whole-type disguise: override both surface types. |
| P73 | Map boss burn text to --fire-route N. |
| P74 | False sealed inference: pass --sealed none. tighten thorn detector to avoid false SEALED_COLS on seal-less boards. |
| P75 | Combo floor plus routed constraint may fail routing. |
