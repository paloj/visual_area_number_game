# Visual area number game

The revised game is **`visual_game.py`**. It measures arithmetic-task accuracy and
response time across screen regions using brief questions that alternate between
the fixed screen center and other locations.
The original prototype is archived under `legacy/`, separate from the current application.

See [the development roadmap](ROADMAP.md) for planned features and release targets.
The [competitor comparison](COMPETITOR_COMPARISON.md) documents related products,
sources, and the proposed differentiation.

## First launch and experience preferences

The first interactive launch asks you to choose **Gamer** or **Research**. Existing
installations are asked once if they have not made this choice yet.

- **Gamer** starts new-run setup on **Wall Break**, with game-focused menus.
- **Research** starts on **Visual Area Benchmark**, with measurement modes,
  detailed analysis, and technical settings.

Change this in **Customize > Interface > Experience**. Choosing an experience
applies its menu preset; you can then use the existing preset and feature overrides
to show either group of tools. Exposure, question rules, display settings, input
bindings, and saved runs remain unchanged. Live updates and sharing stay independent.
An explicit `--sampling` choice overrides the initial menu default; `--no-menu`
continues to use command-line settings without showing onboarding.

**Continue previous run** opens the most recently updated unfinished run directly,
using its original file and settings. The button shows the player, mode, and progress
and appears only when a continuable run exists. **Quick continue** in the Interface
tab offers **Auto** (shown for Gamer only), **On** (also shown for Research), and
**Off**. **Saved runs** remains available in both experiences for browsing,
continuation, extension, and starting points. Resetting all settings clears the
experience choice, so the selection is shown again.

## Help

Open **Help** from the main menu (or press **F1** there) for **How to play**,
**Reading results**, and **Eye movement**. Help supports keyboard, mouse, and
controller navigation and does not change run settings. The usual setup and
game screens show task instructions without gaze requirements.

Eye movement is free: keeping your gaze on the center is not required. You may
look toward a question when exposure allows time. Alternating central questions
bring the task back to the center regularly; the center marker is a reference,
not an enforced fixation point. The app does not track eyes, so recorded answers
cannot distinguish direct looking from recognition without looking toward a target.

Heatmaps describe task performance with the chosen strategy and settings, not
measured gaze or a clinical visual-field test. Difficult regions do not diagnose
blind spots. Wall Break's visible tiles and feedback make targets more predictable;
Visual Area Benchmark offers a more controlled task with hidden locations and
repeated sampling. Neither mode verifies eye position.

## One-file installer (Windows, macOS, Linux)

Build a single zip that installs on any supported computer with no Python and no
internet connection:

```powershell
.\.venv\Scripts\python.exe tools\build_installer.py
```

This creates `dist\VisualAreaGame-Setup-<version>.zip` (about 190 MB). Share that
zip; it bundles a pinned standalone Python 3.12 and the pinned `pygame-ce` and
`resvg-py` wheels for Windows x64, macOS (Intel and Apple Silicon) and Linux
(x86_64 and ARM64). The recipient extracts it and runs `Setup-Windows.bat`,
`Setup-Mac.command` or `Setup-Linux.sh` (see `README-FIRST.txt` in the zip). Setup
creates a local `.venv` from the bundled Python and installs the wheels offline with
hash checking; if the bundled files do not fit the computer, it falls back to any
installed Python 3.10+ and `requirements.txt`.

- Pins live in `installer/requirements.lock` (wheel hashes) and
  `installer/runtimes.json` (Python runtime checksums). Downloads are verified
  against them. Refresh both with `tools\build_installer.py --relock` after
  changing `requirements.txt` or to update Python, then rebuild.
- `--platforms windows-x64` (or any subset of `windows-x64 linux-x64 linux-arm64
  macos-x64 macos-arm64`) builds a smaller single-OS zip.
- Building needs internet; downloads are cached in `dist/cache`.
- Verify before sharing: `tools\verify_installer.py` builds the zip, checks all five
  platforms statically, then runs the real setup for your OS offline, imports every
  game module and launches the game. `python -m unittest test_installer` is the fast
  guard. CI (`.github/workflows/installer.yml`) repeats the full check on Windows,
  Linux (x64, ARM64) and macOS (Intel, Apple Silicon) and weekly. The full contract
  for maintainers and AI agents is in [installer/SPEC.md](installer/SPEC.md).
- macOS may block the downloaded `.command` file the first time (the build is not
  signed): right-click it, choose Open, or run `sh Setup-Mac.command`.

## Install and run

Windows and Linux use **pygame-ce (Pygame Community Edition)**, installed from
`requirements.txt`. It still imports as `pygame`; do not install the separate
`pygame` package alongside it. See the [pygame-ce documentation](https://pyga.me/docs/).
Python 3.10+ is required. Create a separate `.venv` on each computer; do not copy
virtual environments between Windows and Linux.

### Windows

Run **Install Game.bat**, then **Start Game.cmd**. The installer also migrates an
existing environment from regular pygame to pygame-ce. Close the game first.

### Linux

Run these commands from the project directory (use your distribution's Python 3
and venv package if `python3 -m venv` is unavailable):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python visual_game.py
```

For an existing environment that previously used regular pygame, close the game
and replace both overlapping packages before reinstalling requirements:

```bash
.venv/bin/python -m pip uninstall -y pygame pygame-ce
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "import pygame; assert pygame.IS_CE; print(pygame.version.ver)"
```

The Windows `.cmd`/`.bat` launchers are Windows-only. For Linux, replace
`.\.venv\Scripts\python.exe` in the examples below with `.venv/bin/python`.
Run tests with `.venv/bin/python -m unittest discover -v` on Linux.
Linux gameplay still uses the existing unverified-timing fallback until its
display timing can be verified; changing the pygame package does not validate
physical monitor timing.

**Have gaps in an existing map? Double-click `Fill Gaps.cmd`.** This takes the latest
adaptive session and creates a separate continuation with up to **800 additional
questions** (400 off-center). Existing answers, exposure, spacing, and question-pool
rules are preserved. It measures missing and lightly sampled locations between
existing paths, targeting three answers per location, and does not expand outside
the selected footprint. The original JSON is never overwritten. P pauses and H
opens the growing map as usual. Restarting the launcher continues from the latest
saved data in a new file.

To choose a specific source or budget:

```powershell
.\.venv\Scripts\python.exe visual_game.py --fill-gaps saves\SESSION.json --questions 800
```

**Double-click `Start Game.cmd` to open the start menu.** Choose **Expand from
center**, **Wall Break**, or **Whole screen** using the buttons; the descriptions
below them summarize each mode. Modes unavailable because of interface settings
or screen size remain visible but disabled. Enter the player name, exposure,
question budget and spacing, then click **Start run**. Click a field to replace
its value; Tab switches fields and Enter starts. Esc returns to the main menu
without creating a session.

Fixed exposure is selected by default. The game checks the display at startup and,
when refresh synchronization is verified, chooses the whole-frame duration nearest
180 ms; otherwise it requests 180 ms using the software timer. You can edit the
value or select calibration instead. A changed fixed value is remembered for that
monitor when you start a run. **Default** restores the latest successfully calibrated
exposure for that monitor, or the refresh-aligned approximately 180 ms default if
there is no calibration. Successful calibration replaces the remembered manual
value and becomes the fixed-exposure default for subsequent new games.

Exposure preferences are stored separately per identified monitor in
`saves/player_settings.json`. Monitor identification is currently supported on
Windows; if it is unavailable or ambiguous, the menu warns you and exposure
changes and calibrations are not remembered for that display.

**Customize** opens a separate panel with Apply, Cancel, and Defaults:

- Calibration floor in milliseconds (default 150). Lower it to opt into shorter
  flashes; short calibration is enabled only after a successful refresh check.
- Minimum calibration frames (default 2; 1-10). At 100 Hz, two frames are 20 ms;
  at 60 Hz, two frames are about 33.33 ms. The millisecond floor also applies.
- Auto pause every N questions (default 48; 0 = never). Breaks happen at these
  intervals in every game mode; the break screen reports recent center accuracy.
- Calibration distance from the center and question font size.
- Center marker arm length in pixels (default 5, matching earlier runs).
- Background, question text, center marker, and Wall Break crack colors as six-digit hex values, with
  or without `#`. A preview is shown. Invisible same-color combinations are rejected.
- Wall Break crack opacity from 0% (hidden) to 100% (solid), applied to both the
  crack and its outline. The default crack color is dark gray (`#56616B`); existing
  saved color choices remain intact. The preview draws cracks behind the question.
- Optional viewing distance and physical screen width in centimeters. These are
  saved notes, not an automatic visual-angle conversion.
- **Key mappings...** (K) opens a submenu to rebind the answer keys 1-9, Pause, and
  Heatmap to letter keys. Defaults: Z=1, X=2, C=3, A=4, S=5, D=6, Q=7, W=8, E=9,
  P=pause, H=heatmap. Each letter may be used once; Pause and Heatmap cannot be M or Q
  (the pause screen reserves them). The number row and numpad always answer 0-9.
  Its own Defaults button restores the key layout. Saved under `key_bindings` in
  `player_settings.json`.

All applied settings are stored in the session JSON; resumed and extended runs
use their saved settings. Advanced settings affect new runs, not a selected old map.
Player name and applied advanced settings, including viewing distance and monitor
width, are remembered in `player_settings.json` inside the chosen saves directory.
They are restored when opening the start menu on the next launch. Canceling the
advanced panel discards its edits; applying it or leaving setup saves the accepted
preferences. Preferences are separate from saved test results.
Colors apply to the test stimuli; menus and report color scales keep their own colors.

## Refresh timing and trial quality

On Windows, the game defaults to SDL's Direct3D 11 renderer and requests VSync.
Before testing, and after a pause, it checks 60 presentation intervals against the
monitor's reported refresh rate after ten warm-up presentations. The renderer must
report VSync and every checked interval must be within 25% of the nominal period.
This is evidence of software presentation cadence, **not proof of physical pixel timing**.

With that check passed, exposures use an integer number of refresh frames, rounded
to the nearest frame (at least one). The start screen shows requested and planned
duration. Question/blank images are prepared before onset, and input is checked
between presentations. During exposure, input polling can therefore add up to
roughly one refresh interval, plus system/keyboard delay; this is not a validated
reaction-time instrument.

Each trial saves requested duration, frame count, planned duration, software-measured
duration, presentation intervals, onset interval, timing flags, and the display-check
index. `actual_exposure_ms` remains a compatibility alias for the **software** measurement;
it does not measure light from the monitor. JSON saves full interval arrays and display
check history; CSV includes the timing summary and flags.

Timing flags are diagnostic information: flagged answers remain included in calibration,
accuracy, heatmaps and sampling decisions. Strict checks record smaller deviations;
relaxed checks tolerate more timestamp jitter. Timing counts remain visible in reports.

During calibration and measurement, the game pauses only for persistent large exposure
errors: at least 10 of the last 20 timed answers differ from their refresh-aligned
planned exposure by at least 20 ms or 15%, whichever is larger. Requested-to-planned
whole-frame rounding does not count as an error. The warning shows mean requested,
planned and actual software exposure, with Continue unchanged, Adjust timing settings,
and Return to main menu choices. Exposure is never automatically changed by the warning.
Explicit adjustments are recorded; past answers retain their original exposure.
Continuing suppresses similar warnings for that saved session unless deviation doubles,
using a fresh 20-answer window. Warning pauses are saved and excluded from Wall Break
play time. These thresholds are development heuristics, not validated scientific limits.

If sync cannot be established, the game permits an explicitly flagged exploratory
run using its software timer at 150 ms or longer. Short calibration is disabled,
and manually requested exposures below 150 ms are rejected. It never treats a
reported VSync setting alone as sufficient. Moving to another display pauses the
test; resumed runs require the saved monitor, window dimensions, renderer VSync
setting and refresh rate (within 1%) when that information is available. Temporary
changes in cadence verification are recorded without blocking resume. The original
frame-counted or software-timer exposure plan is preserved independently of the
latest verification result. Older trials remain unchecked rather than being relabeled.

Saved display details include monitor name/index, display and window resolution,
reported refresh rate, renderer, fullscreen state, Pygame/SDL versions, and software
cadence diagnostics. Brightness, overdrive, VRR configuration, pixel response,
input hardware latency, and physical display delay are not measured by this check.
Refresh rate and VSync state use pygame-ce's cross-platform
`pygame.display.get_current_refresh_rate()` and `pygame.display.is_vsync()` APIs
on Windows, Linux (including X11/Wayland), and macOS. The refresh rate is for the
current window, not simply the first desktop. Unknown rates remain unknown;
no 60 Hz assumption is made. VSync plus a stable software cadence is still required
before frame-aligned timing is enabled. Saved metadata identifies the API source.

The bundled Windows SDL bridge remains optional for additional monitor/renderer
metadata and as a fallback if the public APIs are unavailable. Persistent physical
monitor identity is still Windows-only. Missing API support or unavailable timing
information falls back to unverified timing. Physical timing requires external validation.

From the main menu, choose **Start a new run**, then click the mode selector to choose:

- **Wall Break**: a separate visible-board game. The center starts cleared.
  Choose **Easy**, **Medium**, or **Hard** in the start menu's Difficulty control.
  Easy requires 1 correct answer per square and revives neighbors every 5 misses;
  Medium requires 2 correct and revives every 3 misses; Hard requires 5 correct
  and revives on every miss. Correct answers accumulate, not necessarily in a row.
  Cracks show accumulated progress and deepen with each hit before the square breaks.
  Difficulty is saved with the run and shown in history, the pause menu, and heatmap titles.
  Continuing or extending a run keeps its difficulty; older runs default to Easy.
  Difficulty changes board rules only, independently of calibrated or manual exposure.
  Questions alternate center/off-center, selecting only unbroken squares touching
  a cleared square. Selection balances sides first, then favors nearby and untried
  squares, with increasing priority while they wait, retaining randomness and avoiding
  the last two positions when alternatives exist. Eligible squares must neighbor
  a cleared square (all eight neighbors count). Reaching the required correct answers
  clears that square, plays a brief break animation after the recorded
  answer, and unlocks its neighbors. Incorrect/unsure/timed-out answers leave the
  square intact for later retries. There are no discovery or beyond-failure probes.
  A wrong, unsure, or timed-out **center** answer restores the latest still-cleared
  off-center square. Repeated center misses undo earlier breaks in reverse order;
  the center itself stays cleared. Reaching the difficulty's miss interval
  on an individual off-center square restores all adjacent cleared squares; the
  center remains cleared. A pending off-center target is reselected if
  undoing a break makes it unreachable. The stored answer history is not rewritten.
  Restored squares return at full strength; partially cracked neighbors keep their
  progress. Isolated cleared areas remain active and can generate neighboring targets.
  Each unsuccessful off-center attempt deepens that square's red tint. Counts are
  per square, survive save/resume, and remain if a cleared square is later restored.
  Center penalties do not add off-center misses. Continuing an older Wall Break
  run enables penalties for future answers only; historical center misses are not
  applied retroactively.
  The play screen shows only the board, center marker, questions, and gameplay feedback.
  Open the pause menu to see cleared squares, percentage, and off-center attempts.
  Standard Wall Break has no question budget: the run ends only when the board is
  fully cleared. Its setup hides the question-budget field. Pause, save, and use
  **Previous runs > Continue** across as many sessions as needed; no extension is
  required. Older runs stopped by a question budget can also be continued, keeping
  their answers, difficulty, cracks, and board progress. A fully cleared board is
  finished and cannot be continued. Failed
  squares can be retried beyond the test mode's per-location repeat cap.
  Square spacing automatically grows to fit the question text (at least 48 px).
  During a Wall Break run, **Pause > Debug / Testing** can change the box size.
  At least half of a new square must overlap the old cleared area to remain cleared;
  boundaries and the order of center-miss undo are approximate. Partial cracks,
  per-square mistake counts, and waiting priorities reset. The change is saved
  with the run; answers and their original positions are not rewritten. Reports
  group old positions into the current grid, and positions outside that grid or
  inside its center square do not appear in the off-center map. Total answers
  remain in the statistics.
  Calibration, if enabled, runs before the board appears. Exposure stays fixed.
  **Play time and pauses:** the pause menu, saved-run list, completion
  screen, and heatmap show accumulated active play time and pause count. Timing
  starts after the run instructions, includes delays, questions, responses, and
  ordinary between-question feedback, and freezes when the final square clears.
  Pause-menu time, heatmap viewing, automatic rest breaks, calibration, instructions,
  refresh checks during a pause, and time between launches are excluded. Manual
  pauses, focus-loss pauses, heatmap pauses, and scheduled rest breaks each count
  once; opening the pause menu during an existing rest break does not count twice.
  Time and pauses are recorded in the background without statistics on the play screen.
  Time and pause count are saved with completed answers and when pausing or leaving.
  Older runs without timing data start tracking on continuation and are explicitly
  labeled **since update**; their earlier play time and unrecorded pauses are not
  reconstructed or presented as a complete clearing time.
  P/H and saving work normally; Previous runs supports Continue and Extend, but
  Fill gaps does not apply. Saves are labeled `wall_break` and reports identify
  visible-board game results, which should not be directly compared with hidden-grid
  test heatmaps. Expansion pace and sampling preference do not affect this mode.

- **Visual Area Benchmark** (default): successful answers open neighboring positions.
  Choose Slow, Balanced, or Fast expansion. These change how often the game expands,
  fills gaps, or repeats uncertain locations; exposure stays fixed. Slow expansion
  also requires three successes to open neighbors, instead of two.
- **Whole screen**: automatically choose a grid spanning the screen, including
  corners, from the question budget. Every planned off-center location is visited
  once before the next shuffled pass. A smaller budget gives a coarser map.
  The preview shows exact location and repeat counts; at least 16 questions are needed.
Saved-run actions are separate from new-run setup. Choose **Continue a saved run**
from the main menu, then use **Continue**, **Extend**, or **Fill gaps**. Saved
exposure and question rules are retained.

To make a reusable starting point, choose **Continue a saved run**, select a game,
and choose **Save point**. Enter a name and a measured question number, or leave
`current` to use the latest saved progress. Question numbers count measurement
questions, excluding calibration. Starting points are stored separately in
`saves/starting_points/`; the original run is not changed. A cleared Wall Break
board cannot be used as a starting point; choose an earlier question instead.

To play from one, choose **Start a new run > Load starting point**. By default
previous answers are included in the new run's statistics; switch to **New answers
only** to exclude them from reports and CSV exports. Earlier trials are still stored
internally to reconstruct board progress and sampling. Settings and exposure are
retained, the original screen and timing requirements for resuming still apply, and
the play timer and pause count start fresh. A Wall Break time from a partially
completed starting point is not considered a full-board clear-time record. Finite modes receive a full new question
budget after the starting point. Global interface and key-binding preferences remain
the current preferences. A snapshot of an actively played game uses its latest
saved state; save or pause that game first to include its most recent question.

The preference button cycles **Wider coverage / Balanced / More repeats**.
For Whole screen these aim for roughly 3 / 5 / 10 off-center answers per location,
subject to grid shape and available space. For expansion they change the allocation
and gap targets (1 / 3 / 5 answers). Adaptive coverage remains dependent on answers;
the preview is not a promise to reach the screen edges. All budgets include the
alternating center questions, leaving half for off-center measurements.
Whole-screen coverage means sampling regions, not testing every pixel; sparse
maps still need more measurements to resolve a detailed boundary.

New settings are saved with each run. Continuing retains its original settings.
Sampler version 6 reduces repeat targets in successful local neighborhoods and
stops revisiting settled inner cells. A successful location can open its immediate
neighbors after one answer if at least three nearby measured locations have at
least 90% accuracy and five combined successes, with no observed neighbor below
75%. Slow expansion retains its usual confirmation requirement. A location with
an isolated miss can settle after at least five answers and 80% accuracy when the
same neighborhood support exists. This is a sampling heuristic, not a confidence
claim. Untested gaps remain unknown and still receive measurements; exposure and
spacing do not change. More repeats retains a two-answer gap target for successful
supported locations; Balanced and Wider coverage can use one.

Version 7 adds accelerated discovery when at least 31 of the last 32 off-center
answers are correct and not timing-flagged, and at least 15 of the last 16 center
answers are correct. Balanced/Fast expansion then allocates 70% of slots to discovery,
20% to gaps, and 10% to uncertain edges (with useful-work fallbacks). Discovery
probes are at most two grid steps from an observed location with two successes and
90% accuracy, and are blocked near observed low-accuracy locations. Successful probes
can receive a second answer to support the next step. This intentionally produces a
coarser exploratory map while performance remains high; skipped positions are never
colored as measured. When performance drops, normal gap and edge refinement resumes.
Slow expansion and Fill gaps do not use these probes. Exposure remains fixed.

Version 8 selects among useful regions using recent off-center history across all
task types, rather than balancing outward exploration alone. Regions sampled less
in the last 24 off-center trials receive more weight. When alternatives exist, it
avoids a third consecutive target in one quadrant and positions within two grid
steps of the last two targets. It randomizes task order within 20-trial blocks;
regions are not shown in a fixed rotation. If a region has no available normal
targets, measured locations below the repeat ceiling can receive regional rechecks.
This does not force expansion through failures or assume a symmetric field.
Constraints relax when there are no alternatives, so absolute unpredictability is
not guaranteed. Center/off-center alternation and exposure remain unchanged.
These changes affect target selection; historical results retain their original conditions.

Version 8 also reserves two randomized slots per 20 off-center trials for probes
beyond locations with at least two attempts and zero successes, when candidates
exist. Probes search outward in those directions: 75% prefer positions within four
grid steps of a failed location; the remaining searches may span the screen in
that direction. Previously untested points and isolated one-answer successes are
eligible. Confirmed successes can open neighbors as a separate island. If ordinary
work is exhausted, probes can also use otherwise idle slots. Nearby failure no
longer ends a version-8 run after 24 questions; its question budget remains the limit.
This explores possible disconnected regions but cannot guarantee finding every island.
Explicit Fill gaps runs keep their selected footprint and do not use these probes.

Continuing or extending a version-5, version-6, or version-7 adaptive run now upgrades its future sampling
to version 8 and records the change and answer count in `sampler_changes`. Existing
answers and any already scheduled pair stay unchanged. Older versions and explicit
Fill gaps runs retain their existing rules.
Extending Whole screen adds balanced passes on the same grid, preserving comparability.
Whole-screen runs use Extend rather than the adaptive Fill gaps option.

For direct launch without the menu:

```powershell
.\.venv\Scripts\python.exe visual_game.py --no-menu --sampling whole_screen --questions 400 --sampling-preference coverage --skip-practice --exposure-ms 350
.\.venv\Scripts\python.exe visual_game.py --no-menu --expansion-pace fast --sampling-preference balanced
```

Choose **Saved runs** to browse saved sessions.
Click a run (or use Up/Down or the mouse wheel), then choose:

- **Continue:** finish the remaining questions with the saved settings.
- **Extend:** add the entered number of questions to the existing budget, preserving
  its sampling rules and exposure, in a separate file.
- **Fill gaps:** add up to the entered number of questions between previously
  measured paths, preserving exposure and existing answers, in a separate file.

For an older map with large holes, choose **Fill gaps** rather than Extend, which
keeps that run's original sampler. The additional count includes central trials.

Exposure stays fixed for the run, so locations can be compared at the same duration.
The easiest way to set up on another computer is to double-click **`Install Game.bat`**.
It finds Python 3.10+, creates `.venv` if needed (or rebuilds it if it was copied from
another machine), and installs the requirements. Then start the game with
**`Start Game.cmd`**.

Always run the game and tests with `.\.venv\Scripts\python.exe`, not with a bare `python`:
other Python installations may not have pygame-ce. Manual installation/migration:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip uninstall -y pygame pygame-ce
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "import pygame; assert pygame.IS_CE; print(pygame.version.ver)"
.\.venv\Scripts\python.exe visual_game.py --name Janne
```

Python 3.10+ is required. The revised game uses pygame-ce; it does not require OpenCV
or NumPy. The `.venv` in this folder is the project environment.

For direct command-line runs, add `--no-menu --skip-practice` to use a fixed
**150 ms** exposure. Choose another duration with `--exposure-ms`:

```powershell
.\.venv\Scripts\python.exe visual_game.py --name Janne --no-menu --skip-practice
.\.venv\Scripts\python.exe visual_game.py --name Janne --no-menu --skip-practice --exposure-ms 250
```

The selected duration is shown before measurement and saved with the session,
along with a flag recording that practice was skipped. Resume retains those settings;
skip/exposure flags are for new sessions only. Without the menu, omitting
`--skip-practice` starts off-center calibration. The menu is not shown when resuming a session or
regenerating a report.

Default sessions start close to the center and expand after successful answers. For a
shorter exploratory run, custom spacing, or the original uniform grid:

```powershell
.\.venv\Scripts\python.exe visual_game.py --name Janne --questions 320
.\.venv\Scripts\python.exe visual_game.py --name Janne --spacing 32
.\.venv\Scripts\python.exe visual_game.py --no-menu --sampling uniform --grid 11 --repeats 10
.\.venv\Scripts\python.exe visual_game.py --windowed --questions 48
```

## Procedure

1. Calibration alternates center and off-center questions, starting at **500 ms**.
   Off-center flashes appear **96 pixels from the center** in eight shuffled directions
   (reduced only if needed to fit the screen). Each search block has eight central
   and eight off-center questions: passing requires **7/8 central and 6/8 off-center**.
   Passing shortens exposure through 350, 250, and 150 ms by default; an initial failure increases
   it to 750 and then 1000 ms. The last passing duration is checked with a separate
   **32-question confirmation block**, requiring **14/16 central and 12/16 off-center**.
   Failed confirmation moves to the next longer duration and confirms again.
   With a lower Advanced calibration floor and verified software refresh cadence,
   the search also uses shorter candidates (100, 75, 50, 33, 20, and 10 ms), rounded
   to supported frame counts and limited by the selected minimum frame count/floor.
   Duplicate frame counts are removed. The actual candidate list is saved for resume.
   New calibrations also refine the interval between a passing and failing duration
   before confirmation. For example, a pass at 250 ms and failure at 150 ms leads
   to a test at 200 ms. Midpoints are frame-aligned when synchronization is available;
   refinement stops within 25 ms or two frames, whichever is larger. This avoids
   choosing an overly easy duration solely because of a coarse calibration step.
   After confirmation, new runs offer **Use this exposure** or **Fine-tune exposure**.
   Fine tuning adds off-center calibration blocks and a final confirmation, narrowing
   the passing/failing bracket to **5 ms or one display frame**, whichever is larger.
   It is optional and requires verified refresh synchronization and an available
   finer step above the calibration floor. Candidates always use whole display
   frames; requesting finer calibration does not promise physical 5 ms increments.
   The choice screen shows the next duration and frame interval. Esc saves the
   pending choice or current calibration block for continuation from Previous runs.
   Completed calibrations and their measured runs keep their existing exposure.
   If 1000 ms cannot pass, save calibration without starting measurement.
   The confirmed exposure stays fixed during measurement. Calibration answers are
   excluded from heatmaps, and interrupted blocks resume without losing answers.
   This is a starting-difficulty heuristic, not a validated threshold estimator;
   a fixed pixel distance is not a standardized visual angle.
   It does not guarantee success farther from the center or assume a heatmap shape.
   Existing sessions retain their original calibration method; manual exposure
   via Skip practice is still available. New sessions include zero operands but
   display them as **Z**, in both practice and measurement. **The answer is chosen
   first**, then its operands: each shuffled block of **45 questions contains five
   of each answer 1-9**. Exactly nine questions in that block contain one Z (20%).
   Five of those are the answer-1 questions, which necessarily use Z+1 or 1+Z;
   the other four Z slots are randomly selected. Remaining questions use randomly
   chosen nonzero operands that add to the selected total.
   `Z+Z` is excluded, so numpad 0 is never needed. Consecutive repeats remain possible.
   Practice, central trials, and off-center trials have separate balanced streams.
   This makes Z 10% of displayed operands over complete blocks. Partial blocks can
   differ. Answer totals are balanced; individual operand digits need not be.
2. A configurable delay precedes each question. Auto (the default) uses twice the
   planned exposure; Fixed uses the chosen delay in milliseconds.
3. Measured questions strictly alternate **center, off-center**. By default,
   off-center positions start at the eight neighbors of the center on a fine lattice
   with **32-pixel spacing**. Cardinal neighbors are 32 pixels away; diagonal ones
   are about 45 pixels away. `--spacing` changes this distance. The question stays
   inside the screen. There are no distractors.
4. Normally **two correct answers and 75% accuracy** at a location open its eight
   neighbors. Version 6 can open neighbors sooner with the local support described
   above, and stops routine repeats in settled successful areas. Locations with no
   successes in three attempts stop local expansion there. The sampler prioritizes
   **outward exploration for 40% of off-center trials**, **gap filling for 35%**,
   **uncertain-edge repeats for 20%**, and **interior checks for 5%**, when available.
   Gap filling samples between previously tested points in the same row or column,
   next to an observed location, normally targeting three answers per location;
   consistently successful areas use lower targets in version 6. It does not
   interpolate scores or assume that an untested location is successful. When the
   number of untested internal locations exceeds 25% of tested locations (minimum
   eight), outward slots temporarily become gap-filling slots to prevent long spokes.
   Empty categories fall back to other useful work. Outward exploration favors
   the outermost eligible locations and confirms promising first successes,
   sharing opportunities among eight directions. Mixed results get repeat checks;
   occasional inner checks monitor consistency. Exposure stays fixed. There are
   **no random distant probes**, including when the local frontier is exhausted.
   Ordinary frontier targets are within one lattice step of the center or a qualifying
   location. Accelerated discovery and beyond-failure probes use the exceptions above.
   Different directions can expand independently; no circle, oval, or other boundary
   is fitted. This bounds local expansion, not the distance between targets on
   opposite sides of the center (a center trial always comes between them).
   Locations receive at most `--repeats` answers (default 10, minimum 3).
   Older samplers stop after 24 initial failures; version 8 continues probing beyond
   failed locations. When no eligible locations or probes remain, save the partial map
   and finish.
5. The default **upper budget is 1600 measured questions**, including central trials.
   `--questions` changes it (use an even number). A partial map is available on exit;
   reaching the budget does not mean that the whole screen has been mapped.
   For the older balanced screen-wide sampling, use `--sampling uniform`: `--grid`
   then controls the square grid (default 9 x 9), with a shuffled visit to each
   off-center region in each pass and a random position within each region.
6. Breaks occur every N measured questions (default 48; set Auto pause to 0 for none). Partial maps are generated at breaks.
   The recent central accuracy is shown to help the player decide whether to rest.
   Mistakes are recorded as data, not lost lives.

## Controls and recording

- **0-9**, including numpad: answer. The answer keys 1-9 can also be remapped to
  letters in Advanced settings > Key mappings (default Z=1 through E=9, for keyboards
  without a numpad).
- **Space during a question:** couldn't tell (recorded as `unsure`, incorrect).
- **Space on an instruction/break screen:** continue.
- **P** (remappable): pause at any time during practice or the measured test.
- **Esc on pre-game intro screens:** return to the main menu, including when practice
  is skipped. The unstarted run is saved without adding answers.
- **Esc during calibration:** save completed calibration answers and return directly
  to the main menu, including from calibration instructions. On the pause screen,
  Esc resumes. Continue the saved run later through Previous runs.
- **Return to main menu:** on the pause screen, click **Save and return to main
  menu** or press **M**. The current run is saved for Previous runs > Continue;
  a off-center question in progress counts as missed. This also works during calibration and
  Wall Break. Quitting is available from the pause menu or main menu.
- **H** (remappable): pause, generate the current heatmap, and open it in your browser.
- The pause screen has clickable **Continue**, **Generate and open heatmap**, and
  **Save and exit** buttons. P, Space, or Enter continues. H generates a report.
- **Esc during play / close window:** open the pause menu. During the display timing
  check, Esc or closing the window returns to the main menu. Losing focus pauses play.
- **Q during play, instructions, or calibration:** no quit action. On the pause
  screen, Q selects **Save and exit**; the main menu also provides **Exit**.
- Pausing saves all completed answers. A pause (including losing focus) while a
  off-center question is showing or awaiting an answer records that question as
  missed (`outcome: "paused"`), so pausing cannot be used to see it again or to
  stall. A pause during a central question, or before the question appears,
  restarts it with a fresh pre-question delay and timer on Continue. Pauses are
  logged with timestamps and the completed-trial count.
- Heatmap generation writes both **SVG and PNG** beside the session JSON in `saves/`.
  The game minimizes to make the browser accessible and remains paused until you
  return and choose Continue. Reports include only completed measured trials.
- Unrecognized keys do not count as answers. Key repeat is disabled; keys must be
  released between trials. There is no cheat shortcut.
- Default response deadline is 5 seconds from question onset (`--timeout` changes
  it). No response becomes an explicit `timeout` and counts toward coverage.
- The question remains visible for the selected exposure even if answered early.
  Only the first valid response is accepted. In Wall Break, feedback starts immediately
  and the question stays visible over it until the exposure ends.

Each completed trial is saved immediately. An interrupted trial is not counted;
resuming retries its scheduled position and question. Saved files in `saves/`:

- **JSON:** authoritative session, settings, scheduled question pairs, practice,
  and trial records. Adaptive pairs are chosen from previous results and saved
  before display. Writes use atomic replacement.
- **CSV:** one trial per row, with exact text-center coordinates, phase, cell,
  numeric operands, displayed question text, zero notation, requested exposure,
  measured software exposure, entered response,
  outcome, correctness, response time, and frontier/wide-probe selection type.
  All durations are in milliseconds.
- **SVG:** accuracy, median correct-response time, and coverage maps. Open in a
  browser. Untested cells remain gray. Hover locations for counts; brighter coverage
  colors indicate more answers. Adaptive reports include a central close-up with
  accuracy and answer counts. Uniform reports mark counts below 10 with `*`.
  Screen aspect ratio is preserved; no circular model or interpolation is imposed.
  Center performance is reported separately and practice is excluded.
- **PNG:** portable image of the same heatmap, generated on request and when exiting.

Resume or regenerate a report (replace the example filename):

```powershell
.\.venv\Scripts\python.exe visual_game.py --resume saves\Janne_SESSION.json
.\.venv\Scripts\python.exe visual_game.py --report saves\Janne_SESSION.json
```

Resume uses saved settings and requires the same display resolution. Keep the
same physical screen, seating distance, and posture. Use `--windowed` again when
resuming a windowed run. Old CSV files cannot be resumed or reliably turned into
spatial maps because their central-trial coordinates were recorded incorrectly.
Existing JSON sessions retain their saved sampling and question rules on resume,
including the earlier adaptive version's wider probes and zero operands. Start a
**new session** to use outward-priority sampling and the balanced Z pool without Z+Z. Practice runs again
for the changed question pool; previous data is never remapped or mixed in.

## Interpretation and development

This is an exploratory screen-task map; see [Help](#help) for how to interpret it.
Ten answers per region are still noisy. A finer grid increases both
spatial detail and the required trial count; a partial map can be saved at any time.
Exposure and response timings are software estimates around display updates, not
measurements of physical monitor onset. The recorded actual exposure can differ
from the target because of frame scheduling. Accuracy combines seeing, recognizing,
calculating, and entering the answer. Physical visual angle is not measured.
A successful response pattern need not be circular. Adaptive sample counts
are deliberately uneven and depend on prior answers. Expansion and stopping rules
are exploration heuristics, not statistically established boundaries. A failed
frontier does not prove that everything beyond it is invisible. Small or disconnected
successful regions can still be missed. Colored tiles mark sampled locations rather
than measuring every point within their area.

Run automated checks with the project's `.venv` (not a global Python):

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Dashboard JavaScript regression tests also run when Node.js is installed; otherwise
those tests are skipped. Node.js is not needed to play the game or use the dashboard.

## Historical prototype

The original OpenCV implementation and notes are archived in `legacy/`.
They are not part of the supported Windows/Linux/macOS application or installer.

### Interface presets and overrides

Open **Customize > Interface** to choose the **Standard**, **Play**, or **Research**
menu preset. The Gamer experience initially selects Play; Research selects Research.
These menu presets are separate from the starting mode selected by the experience:

| Preset | Play modes | Measurement modes | Detailed analysis | Technical settings |
| --- | --- | --- | --- | --- |
| Standard | Show | Show | Show | Hide |
| Play | Show | Hide | Hide | Hide |
| Research | Hide | Show | Show | Show |

Each group has a **Preset / Show / Hide** override. **Show all features** always
restores access; **Use preset defaults** clears overrides. P cycles presets and
1–4 cycle the feature overrides while the Interface tab is open. Changing a preset
resets visibility overrides, but keeps sharing tools and live updates unchanged.

Menu presets and feature overrides never change exposure, calibration, questions,
sampling, selected test mode, or saved trials. The experience sets the starting mode
when opening a new run. A currently selected mode remains available
even if its group is hidden, until you explicitly choose another mode. Continue,
Results, Customize and Exit remain accessible, including results from hidden modes.
Technical tabs and Wall Break appearance fields follow the relevant feature groups.

#### Screen size and menu size

Menus and messages size themselves for the screen. Up to 1440 pixels of screen
height (1080p, 1440p including ultrawide, 1366×768, 1280×720 and similar) they look
exactly as before. Taller screens scale up in quarter steps relative to 1440p (4K ×1.5,
5K ×2, 8K ×3), and screens too small for the menus scale down (down to ×0.5).
**Customize > Interface > Menu size** (U) overrides this with 50%–400%; it is applied
immediately, is never
larger than the screen can hold, and is a display preference only: it is not saved in
sessions and never changes results. Use 100% to keep the pre-scaling look on a tall screen.

The question size, neighbor spacing, calibration distance and center marker are
measurement settings and are **never** scaled automatically, because they define what
was tested. On screens taller than 1440 pixels the new-run setup offers
*Use N px text* (Ctrl+U) once per screen resolution: it sets all four to the same share
of the screen height as the defaults have on 1440p (4K: 48 px text, 48 px spacing, 144 px
calibration distance, 8 px center marker arms). **Keep** leaves them as they are. Neither
choice touches saved runs, and a run changes only when you start a new one with the
suggested sizes. Different sizes or resolutions are different setups, so such runs are
not combined with earlier ones in results comparisons.
On very small screens or with very large text, a mode that cannot fit (such as Wall
Break) is skipped when choosing a mode and explained instead of failing at Start.

**Sharing tools** exposes browser/OBS setup; **Live updates** controls the background
service. Either can be enabled without the other. The gameplay screen remains free
of statistics. Existing preferences retain their effective live setting during
migration: old Auto + Research configurations that disabled live updates become Off.

### Customize and arithmetic

Open **Customize** from the main menu or new-run setup. Tabs separate Appearance,
Timing, Questions, Display notes, Controls, and Live. Apply saves all tabs; Cancel
discards changes. Defaults resets stimulus and Live preferences; key mappings have
their own Defaults button. Ctrl+Tab changes tabs and Tab moves between fields.

In Questions, select any combination of addition, subtraction, multiplication and
division. Addition remains the default. Answers stay integers from 1–9, balanced
in 45-question blocks per stream. Selected operations are shuffled in balanced
blocks. Division is always exact with a nonzero divisor; subtraction stays positive.
Subtraction can use operands up to 18 and division up to 81. Multiplication uses
single-digit factors. Z represents zero, is limited, and Z+Z is excluded. Calibration
uses the same operations. Wider questions may require larger grid spacing.
Continued runs retain their saved settings.

### Results & analysis

Choose **Results & analysis** on the main menu to generate and open a standalone
`saves/results_analysis.html` in your browser. It works offline and contains the
current saved JSON run history. Reopen it from the game to refresh the snapshot.
You can also open **Results & analysis** from the pause menu. This saves the current
progress and opens the dashboard with that run selected. The game stays paused
until you return and choose Continue.

Select runs to compare them; **Select compatible runs** selects matching settings
for the same player. Combined maps require compatible settings and count identical
inherited trials from extensions/refinements once. Original saves are never changed.

The report includes central/off-center accuracy, spatial coverage, measured-cell
heatmaps, timing flags, correct-response mean/median/90th percentile, question and
answer difficulty with Wilson 95% intervals, Z/1 comparisons, expected-answer
repeats, and saved Wall Break time/pause counts. Practice is excluded. Flagged timing
is included by default and explicitly counted; the dashboard offers an optional exclusion filter. Unknown timing is retained and explicitly counted. Difficulty
comparisons are descriptive: position, exposure and sampling can affect the results.
Sequence statistics describe each selected run separately, including inherited history.
The portable HTML includes player names and results; review it before sharing.

#### The results hub

The page opens as a hub with a top bar: **Overview · Runs · Compare · Live · Data**.
The bar has an audience selector plus detail and sharing controls:

- **View**: *Standard*, *Gamer*, *Share*, or *Science* emphasizes the relevant menus.
  This is a local browser preference; it never changes the selected runs, quality
  filter, recorded data, or live-update switch. **Customize this view** offers
  feature overrides and **Show all features**.
- **Detail**: *Simple* shows cards and the heatmap; *Detailed* (default) adds
  comparisons, question difficulty, response times and timing notes; *Technical* also
  lists each selected run's setup and timing counts on the Data page.
- **Sharing tools**: on by default. When on, the Live page offers share setup.

Wall Break runs get a game-style overview (squares cleared, active time, pauses, best
clear time). Best clear times require a fully cleared board and a complete play
timer. Partial or unknown historical timing is excluded from records and labeled
as partial in the overview. Hidden-grid and visible-board results should not be compared directly.
Initial visibility follows **Customize > Interface**, and sharing follows **Customize > Live**.
The browser remembers local overrides. Choosing Share emphasizes sharing options
but does not enable sharing tools or start a live server; use the separate switches.

Pre-game instructions for new and continued games have a **Don't show again**
checkbox (keyboard: **I**). Restore them with **Customize > Interface > Show
pre-game instructions**. This preference does not hide calibration, break, or
completion messages and does not change test settings.

#### Live views and sharing

The live heatmap has an **Auto zoom** checkbox, selected by default. It fits the tested off-center area
with a small margin and keeps the center marker visible. The view expands as new
locations are tested; turn it off to see the full screen. Share and overlay URLs
include this choice. With no off-center answers yet, the full screen is shown.

The accompanying `live_current.html` follows the current run rather than the
selected saved result. Open it (or its heatmap, stats or keypad view) before a game starts
and leave it open: it waits and reconnects automatically when a run starts,
including a new run. These local views need the game to use the same saves folder
and update as answers are saved. They show the last data as disconnected when the
game stops.

**Customize > Live** sets whether the game starts the local live endpoint:

- **Auto** (default): starts live updates during a run, independently of the interface preset and sharing tools.
- **On**: always starts with the game.
- **Off**: nothing runs in the background. Applying Off also stops previously opened
  run-specific servers. Changing audience, detail, or sharing tools never changes this setting.

The summary screen before each run shows the current status. Only one current-game
endpoint can use port 47184 at a time; the summary says if it is unavailable.

With sharing tools on, the live page has a **Share setup** section: choose a
format, preview the overlay on a transparency checkerboard (with demo data), and copy
a URL for an OBS Browser Source at the size shown. Copied URLs always use real data;
**Copy positioning URL** uses demo data so you can place the source without playing.
Overlays never show the player name and have a transparent background.

**Keypad** adds an input overlay with **Numpad**, **Horizontal row** and **Vertical
column** layouts. Choose **Keyboard keys** or **Numbers only**, then pick a
highlight color or enter its six-digit hex value. Set **Highlight duration** from
50 to 2000 ms (default 300 ms). Use its **Open**, **Copy** or
**Preview** button like the other widgets. Layout, style and color stay in the
copied URL; the suggested Browser Source size follows the layout. **Show keypad**
also displays it beside the main live heatmap (below it for the horizontal layout
or on narrow screens).

Each gameplay number press flashes for the chosen duration, including mapped keyboard and
controller answers and presses made before a question or after an answer. The
overlay shows the input, not whether it was accepted or correct. Menu typing is
excluded. These transient events go directly to the live worker without waiting
for a save, and are not added to result files. Stale events are discarded instead
of replaying on connection; slow or disconnected viewers never hold up play.

Live-view choices are cached in the browser and, while the game is available,
saved in `.live-view-settings` in the saves folder. They carry over to new runs,
including run-specific views that use another local port. An explicit setting in
an overlay URL takes precedence without replacing your defaults. If saving is
unavailable, the page reports whether it could remember settings in the browser;
reopen it with the game running to synchronize pending choices. Saved Off choices
for auto zoom or sharing tools remain Off. These preferences never alter test
settings or saved answers.

The live **View** selector only emphasizes different sections and changes the
explanation: Standard shows the overview, Gamer emphasizes statistics, Share
emphasizes sharing controls, and Science emphasizes timing details. On the results
dashboard, the same selector also chooses which analysis controls are visible.
Neither selector changes the measurement or turns live updates on or off.

The current-game view and the `.live-token` in the saves folder contain a local
access token; do not share them. The results report itself remains a static
snapshot and can be copied separately, but its local live links then need the
accompanying view. For OBS URLs tied to a particular run, use **Share / live view** in the game's pause menu; those URLs require that run's server to be
available.

Command-line alternative: `python results_analysis.py saves`.

### Bounded adaptive failure exploration

Adaptive sampler v9 keeps exposure fixed and probes 2-4 grid cells around repeated
failures. Two observations allow two-cell steps; additional failures can allow
three or four. Dedicated neighboring-cell repeats help trace the sides and inner
edge of a difficult patch. New local evidence enables gradual further exploration,
including good areas beyond failed regions. Isolated legacy outliers do not anchor
new probes. Failed regions describe performance on the tested task and settings.
Resuming ordinary adaptive runs using versions 5-8 records an upgrade to v9;
Wall Break, whole-screen sampling, and gap-filling runs keep their existing rules.

### Delay before each question

**Customize > Pacing** defaults to **Auto** in every mode. **Fixed** (0-5000 ms) is an explicit override.
Auto uses twice the upcoming question's refresh-aligned planned exposure: for
example, 150 ms gives 300 ms, and 250 ms gives 500 ms. The fixed value is retained
but ignored in Auto. Calibration follows the same policy as its exposure changes.
This controls the pre-question delay; key release, saving, feedback, and display
synchronization can add time after an answer. Exposure itself does not change.
Settings persist for new games and are saved with each run. Old preferences using
the former Fixed / 500 ms default migrate once to Auto; later explicit Fixed choices
are remembered. Continuing a run retains its explicitly saved pacing mode. Each new trial records its configured
delay, and analysis separates runs with different pacing policies.

### Pause-menu development controls

**Pause > Debug / Testing** changes the current run's question pacing between
Auto (2 x planned exposure) and Fixed (0-5000 ms). Apply takes effect for upcoming
questions; Cancel leaves the run unchanged. Exposure and global Customize defaults
stay unchanged. The saved run retains each pacing change with its previous/new
values and completed-answer count. Reports label these runs **[timing changed]**
and keep them separate from runs with unchanged settings, even if pacing is later
restored to its original value. Resume keeps the latest saved pacing.
Wall Break has a **Wall** tab with **Wall box size** and **Explode radius from center**.
The box-size label shows the valid range for the screen and font. Invalid values
keep the menu open with an error so they can be corrected.

Set an explosion radius in pixels and press Apply to clear squares whose centers
fall within that distance of screen center; 0 disables the action. It must leave
some uncleared squares for testing. Existing answers are untouched, outside cracks
and mistake counts are preserved, and pending targets move onto available squares.
Explosions are saved as debug actions and mark board-clear timing as incomplete;
they do not create correct answers or player-earned breaks. The radius resets to
0 when reopening the menu. Resizing and explosions apply only to this run and
are recorded for resume and starting points.

### Selecting a previous run

The continue menu uses three steps: select a saved game, choose an available
Continue / Extend / Fill gaps action, then press **Start**. Additional measured
questions appear only for Extend and Fill gaps. Switching games clears the action
selection. Up/down or the mouse wheel selects games; Tab cycles available actions,
1-3 selects an action when not editing the question count, and Enter starts the
chosen action. Selecting an action alone never starts a run.

### Viewing results with the game closed

Open `saves/results_analysis.html` in a browser to browse the saved snapshot,
switch between runs, compare results, and open saved SVG heatmaps. No standalone
results server is needed. The game regenerates this snapshot when leaving a run;
`python results_analysis.py` can also regenerate it without launching the game.
Refreshing the HTML alone shows its embedded snapshot; use the folder controls
below to read newer JSON saves directly. Dedicated live answer updates require the game's separate live service and Live updates enabled.

### Browser folder access and saved SVG reports

Use **Open saves folder** in the dashboard to grant read-only access. **Refresh
results** reloads saved runs without Python or a server, and **Auto refresh (3 s)**
checks for new answers while the page is visible. This also works while the game
is running; selection is preserved by filename. The browser never changes saves.

Where supported, the folder handle is remembered in browser storage. A later
visit may require clicking Refresh results to renew permission. If direct folder
access is unavailable, the folder-selection fallback loads a snapshot; select the
folder again for updates. Cancelled or denied access keeps the current results.
**Use embedded results** restores the original snapshot and stops automatic refresh.

The **Saved heatmap** page displays the selected run's SVG inside the dashboard,
keeping navigation visible. Existing SVG contents are embedded when the HTML is
generated, making the report portable (and increasing its file size). Folder
refresh also reads new or changed SVGs. A saved SVG may lag behind the newest JSON
answers; Overview always calculates its heatmap from the currently loaded answers.

### Automatic connection while playing

The results dashboard first tries the game's existing authenticated local live
service. With an active run and **Live updates** enabled, opening or refreshing
the dashboard reads saved runs through the game without requesting folder access.
Auto refresh uses that connection first too. SVG reports are fetched only when
needed. This is part of the existing game worker, not a standalone results server.

When the game connection is unavailable, the last loaded or embedded results stay
visible. A user-initiated offline refresh can request access to a remembered folder
or open the folder picker. Background refresh never opens a permission prompt.
The live worker stops when returning to the main menu or exiting; Live updates Off
also disables this route. Browser/OS network policies may still restrict a local
connection independently of folder permissions.


### Wall box and question text sizing

Wall Break boxes can be as small as **16 pixels**, independently of the question
font. Fixed-size text may extend across neighboring squares. The new-game setup,
Customize Appearance/Text tabs, and pause debug Wall/Text tabs show a scaled preview
of the central square, neighboring squares and the text together; their proportions
are preserved and overlap is indicated.

**Fit text to square** disables the fixed font input for Wall Break and uses the
largest font that fits the entire enabled question pool inside the square (with
2 pixels of padding on each side). A single font size is used for all questions,
including calibration. The default minimum and maximum are **4 and 512 pixels**;
the configurable range is 4-1024. If the chosen minimum prevents fitting, the preview
warns about overlap. The saved fixed font remains available when fitting is disabled.
These settings persist and are stored with results. Each presented trial records
its rendered font size; debug changes are also recorded in the run history.


### Live-view update latency

Live views and their heatmap/stat widgets subscribe to saved-answer notifications
using server-sent events. The existing background worker checks for file changes
about every 50 ms and notifies connected views, which fetch the latest snapshot.
This removes the normal one-second polling wait without putting browser or network
work in the stimulus timing loop. Updates follow completion of the exposure and
saving, not an early keypress while a question is still displayed.

The refresh control sets fallback polling (and demo playback). Polling continues
if event streams are unavailable; streams reconnect automatically after the game
worker restarts. Multiple widgets can stay connected without blocking snapshots.
Reload/regenerate older live HTML files to use this behavior.


### Concurrent games and save failures

An active game holds an OS-managed writer lock for its run: Windows uses byte-range
locking and Linux/macOS use advisory file locking. A second game cannot continue
the same run until the first exits or returns to the menu. Locks release when the
process exits, including crashes; the remaining `.json.lock` sidecar is harmless
and must not be deleted while a game is using it. External editors do not participate
in these locks, so close the run before editing its save manually.

JSON progress is authoritative. Saves use unique temporary files and atomic
replacement. If only derived CSV export fails, gameplay continues, a console warning
reports that JSON progress is safe, and the next save retries CSV export. Failure
to commit JSON still raises an error rather than claiming progress was saved.


### Shutdown and launcher errors

Shutdown attempts display and live-worker cleanup even if saving fails. A final
JSON save failure remains an error; optional heatmap/dashboard export failures are
reported without preventing resource cleanup. Final reports use the committed save.
The Windows, Linux and macOS launchers forward command-line arguments and preserve
the game's exit status. Unix launchers wait for Enter on failure only when attached
to an interactive terminal.


### Two-step new-run setup

Choose **Start a new run**, select one of the three mode cards, then Continue.
**Visual Area Benchmark** is the main, more controlled measurement mode (existing
saves retain the internal `adaptive` identifier). **Wall Break** is a game mode:
visible tiles and feedback guide attention, so its gameplay heatmap should not be
directly compared with the benchmark. **Whole screen** samples broad coverage.

The second view shows player, exposure/calibration, and question count or Wall Break
difficulty, with a preview beside the fields. **Advanced settings** starts collapsed;
expand it for spacing, coverage/expansion strategy, detailed Customize controls,
starting points, and exposure reset. Changed settings have a visible indicator.
Back preserves edits. Ctrl+G toggles advanced settings; Ctrl+P toggles fixed exposure
and calibration. Enter on the mode screen proceeds to setup; Enter in setup starts.
The main menu's **Saved runs** opens the saved-run browser. **Continue previous run**
resumes the latest unfinished run directly when Quick continue is enabled.


### Background progress saving

During measured play, one worker thread writes copied session snapshots. A newer
pending snapshot replaces an older pending snapshot for the same run; an active
write finishes first. JSON and CSV keep their atomic replacement behavior. The
game thread owns the run lock until the worker has drained and stopped.

Pause, scheduled breaks, debug edits, completion and exit wait for outstanding
writes. JSON save failures stop further queue submissions and are displayed before the
game closes, as well as printed to the console. CSV-only failures remain warnings
(the JSON progress is safe) and appear in the pause menu and console. Check disk space and permissions
before reopening the last committed save. A crash or power loss can lose progress
that was still queued. Background saving avoids waiting for disk writes between
answers, but copying/serializing large sessions still consumes CPU time.


### Returning to menus

Returning to the main menu and selecting a saved run reuse the existing game
window. A loading card stays visible while saves and report exports finish;
window events continue to be processed during transition work. The menu reuses
the last display timing information, and starting/resuming play still checks
timing again. Only exiting the app closes the game window.


### Pause results and continuation keys

The pause menu combines heatmaps, analysis and live-view links under
**Heatmap dashboard / Live**. The configured heatmap shortcut opens that same
dashboard. Live-update preferences still control whether live views are enabled.
Information screens accept Space, Enter or numpad Enter to continue. During a
question, Space retains its separate “unsure” meaning.


### Native controllers

SDL-recognized controllers work directly on Windows, Linux and macOS alongside
the keyboard. The first recognized controller is active; a second connected pad
does not steal control. Disconnecting the active controller pauses play. Unsupported
controllers may need an SDL mapping or can still use external keyboard mapping.

Menu controls use physical positions: D-pad/left stick moves focus, the south
button (A/Cross) selects, east (B/Circle) goes back, and shoulder buttons switch
tabs or page saved runs. Selecting an editable field opens an on-screen keyboard.
Its Start button applies text; Back cancels. Keyboard and mouse still work.
On information screens, south continues, D-pad scrolls, and north toggles the
intro checkbox. Start pauses play and resumes from the pause menu.

Customize > Controls > Controller bindings changes direct answers 1–9 and Unsure.
Select an action, then press a button or trigger. Assigning an occupied button
swaps the two actions. Back/Select cancels capture. Apply in both the binding
screen and Customize to save; Cancel keeps previous bindings. Bindings use SDL's
logical button positions and persist across devices and restarts. Reset all
settings also resets controller bindings.

Defaults: 1–4 use south/east/west/north; 5–6 use left/right shoulder;
7–8 use left/right trigger; 9 uses left-stick click; Unsure uses right-stick click.
Start is reserved for pause, Back/Select for the heatmap dashboard. Inputs fire
once per press; triggers use separate press/release thresholds. All answer buttons
must be released before the next stimulus. Raw results record input source,
controller name and the active answer bindings; dashboard question history shows
input source. Controller mapping familiarity can affect response times, so compare
input methods with care. Physical-device testing on each OS is still recommended.
