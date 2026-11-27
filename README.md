# Visual area number game

The revised game is **`visual_game.py`**. It measures addition-task accuracy and
response time across screen regions while the player keeps looking at the center.
The original `numberadding.py` and its local edits are preserved as a legacy prototype.

## Install and run (Windows / PowerShell)

**Double-click `Start Game.cmd` to open the start menu.** Choose the player name,
toggle **Skip practice**, and enter a fixed exposure in milliseconds. You can also
set the question budget and distance between neighboring locations. Click **Start
game** to begin. Click a field to replace its value; Tab switches fields and Enter
starts. Esc exits without creating a session.

The menu suggests **350 ms** when no exposure was supplied. This value is used only
when Skip practice is checked; otherwise practice selects the exposure. Exposure
stays fixed for the run, so locations can be compared at the same duration.
The launcher requires the environment below (already installed on this computer).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe visual_game.py --name Janne
```

Python 3.10+ is required. The revised game uses Pygame; it does not require OpenCV
or NumPy. A local `.venv` has been prepared during development.

To **skip practice**, add `--skip-practice`. This uses a fixed **150 ms** exposure
(the duration used in your recent runs). Choose another duration with `--exposure-ms`:

```powershell
.\.venv\Scripts\python.exe visual_game.py --name Janne --skip-practice
.\.venv\Scripts\python.exe visual_game.py --name Janne --skip-practice --exposure-ms 250
```

The selected duration is shown before measurement and saved with the session,
along with a flag recording that practice was skipped. Resume retains those settings;
skip/exposure flags are for new sessions only. Without `--skip-practice`, central
practice is selected initially in the menu. Add **`--no-menu`** to run directly
with command-line settings. The menu is not shown when resuming a session or
regenerating a report.

New sessions start close to fixation and expand after successful answers. For a
shorter exploratory run, custom spacing, or the original uniform grid:

```powershell
.\.venv\Scripts\python.exe visual_game.py --name Janne --questions 320
.\.venv\Scripts\python.exe visual_game.py --name Janne --spacing 32
.\.venv\Scripts\python.exe visual_game.py --sampling uniform --grid 11 --repeats 10
.\.venv\Scripts\python.exe visual_game.py --windowed --questions 48
```

## Procedure

1. Central practice uses blocks of 10 questions at 1000, 750, 500, 350, 250,
   then 150 ms. Stop shortening at the first block below 9/10 correct. Use the
   shortest passed duration for the entire measured session. If the first block
   fails, save practice and do not begin measurement. This is an initial heuristic,
   not a validated threshold estimator. New sessions include zero operands but
   display them as **Z**, in both practice and measurement. Totals are sampled
   evenly from 0 through 9: `Z+4` means 0+4, `4+Z` means 4+0, and `Z+Z` means 0+0.
   Use the regular number keys or numpad; **0 remains the answer key for zero**.
2. A 500 ms fixation interval precedes each question. Keep looking at the center.
3. Measured questions strictly alternate **center, peripheral**. By default,
   peripheral positions start at the eight neighbors of fixation on a fine lattice
   with **32-pixel spacing**. Cardinal neighbors are 32 pixels away; diagonal ones
   are about 45 pixels away. `--spacing` changes this distance. The question stays
   inside the screen. There are no distractors.
4. At least **three correct answers and 75% accuracy** at a location open its eight
   neighbors. Locations with no
   successes in three attempts stop local expansion there. The sampler prioritizes
   under-sampled frontier locations, breaking ties toward the center. There are
   **no random distant probes**, including when the local frontier is exhausted.
   Each target is within one lattice step of fixation or a qualifying location.
   Different directions can expand independently; no circle, oval, or other boundary
   is fitted. This bounds local expansion, not the distance between targets on
   opposite sides of fixation (a center trial always comes between them).
   Locations receive at most `--repeats` answers (default 10, minimum 3).
   If all 24 initial nearby attempts fail, stop and report the unresolved transition
   instead of continuing an uninformative run.
   When no eligible local locations remain, save the partial map and finish.
5. The default **upper budget is 1600 measured questions**, including central trials.
   `--questions` changes it (use an even number). A partial map is available on exit;
   reaching the budget does not mean that the whole screen has been mapped.
   For the older balanced screen-wide sampling, use `--sampling uniform`: `--grid`
   then controls the square grid (default 9 x 9), with a shuffled visit to each
   peripheral region in each pass and a random position within each region.
6. Breaks occur every 48 measured questions. Partial maps are generated at breaks.
   The recent central accuracy is shown to help the player decide whether to rest.
   Mistakes are recorded as data, not lost lives.

## Controls and recording

- **0-9**, including numpad: answer.
- **Space during a question:** couldn't tell (recorded as `unsure`, incorrect).
- **Space on an instruction/break screen:** continue.
- **P:** pause at any time during practice or the measured test.
- **H:** pause, generate the current heatmap, and open it in your browser.
- The pause screen has clickable **Continue**, **Generate and open heatmap**, and
  **Save and exit** buttons. P, Space, or Enter continues. H generates a report.
- **Q / Escape / close window:** save and exit. Losing focus now **pauses** the game.
- Pausing saves all completed answers. The interrupted question is not counted and
  restarts with a fresh fixation interval and timer on Continue. It may have been
  seen already; pauses are logged with timestamps and the completed-trial count.
- Heatmap generation writes both **SVG and PNG** beside the session JSON in `saves/`.
  The game minimizes to make the browser accessible and remains paused until you
  return and choose Continue. Reports include only completed measured trials.
- Unrecognized keys do not count as answers. Key repeat is disabled; keys must be
  released between trials. There is no cheat shortcut.
- Default response deadline is 5 seconds from question onset (`--timeout` changes
  it). No response becomes an explicit `timeout` and counts toward coverage.
- The question remains visible for the selected exposure even if answered early.
  Only the first valid response is accepted.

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
**new session** to use smaller local steps and Z notation for zero. Practice runs again
for the changed question pool; previous data is never remapped or mixed in.

## Interpretation and development

This is an exploratory screen-task map, not a verified gaze or clinical visual-field
measurement. Ten answers per region are still noisy. A finer grid increases both
spatial detail and the required trial count; a partial map can be saved at any time.
Exposure and response timings are software estimates around display updates, not
measurements of physical monitor onset. The recorded actual exposure can differ
from the target because of frame scheduling. Accuracy combines seeing, recognizing,
calculating, and entering the answer. Neither fixation nor physical visual angle is
measured. A successful response pattern need not be circular. Adaptive sample counts
are deliberately uneven and depend on prior answers. Expansion and stopping rules
are exploration heuristics, not statistically established boundaries. A failed
frontier does not prove that everything beyond it is invisible. Small or disconnected
successful regions can still be missed. Colored tiles mark sampled locations rather
than measuring every point within their area.

Run automated checks:

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

## Legacy project notes (2021-2022)

The instructions below describe only the original `numberadding.py` prototype.

# visual_area_number_game
Game that shows a simple number adding questions on different parts of screen for a short time to determine the "heatmap" of visual area of understanding of what you see

Recuirements:
- Python 3.x

Imports:
- import sys
- from cv2 import WND_PROP_OPENGL, cv2
- from time import sleep
- from time import perf_counter_ns as pt
- from datetime import datetime
- import numpy as np
- import string
- import random
- import csv
  
 Run:
 - python3 numberadding.py
 
 Commandline arguments (optional):
 -myname -maxtimenumbershowinginms -mintimenumbershowinginms
 
 How to run examples:
 - python3 numberadding.py (name input will be propted)
 - python3 numberadding.py -muburns (no name input prompt)
 - python3 numberadding.py -mrburns -2000 -200 (custom times for max and min times for number question on screen)



#################################################################################
###                             README
#################################################################################

How much do you understand of what you see?
To be more spesific, how far off from the center of your vision can something that requires thinking be at?

Description of the test environment (COMPLETELY UNDETERMINED)
- The subject will be sitting and staring a screen from a distance of 50cm(?)
- The center of the screen will be leveled to eyesight level (+-?)
- The minimum size of the screen/monitor for this game is still indeterminate!! But it will need to be a lot bigger than 15". Closer to 32". THIS IS VITAL TO FIGURE OUT THE CORRECT SCALE!
- The subject will use a 9-digit keypad to insert required data (voice?)

PROCEDURE:
- The screen will be in full screen mode displaying a crosshair(?) or a circle(?) in the center of the screen. Or nothing?
- A random numbers whose sum is from 0 to 9 will appear on the center of the screen. i.ex. 0+0, 2+2, 8+1, 5+0, 3+3, 7+1. Gradyally appearing a shorter and shorter amount of time
(The size and color of the numbers and the backgroud will vary and will be recorded?)
- The subject must give a correct answer to the sum by pressing a corresponding number from the 9-digit keypad
- The system will record the time it took the pair of numbers to appear to the point the subject gave the correct or incorrect input from the keypad
- Gradually every other appearing pair of nubers will start to appear in off center of the screen. In random position but slowly moving away from the center
Every other on the center, and every other randomly off center.
- After hundreds of tests it will be possible to create an area where the subjects will get the answer right and where the answers will start to go wrong as a heatmap. This will represent the visual area of understanding of the subject.
