# Development roadmap

Updated: 2026-12-12

## Product direction

Build an appealing visual-area performance test and game for FPS and RTS players.
Help players explore their performance across the screen, compare monitors and
viewing distances, identify consistently difficult regions, and track practice.
The heatmap should be the product's signature result: interesting to explore,
easy to understand, and useful to compare or share.

The central product question is: **What can you reliably understand across your
screen, and how does your setup change that?**

The [competitor comparison](COMPETITOR_COMPARISON.md) identifies relevant visual
training, mapping, and aim-training products. Our intended distinction is a
coherent combination of spatial understanding maps, controlled setup comparisons,
reproducible tests, transparent measurement quality, and enjoyable Wall Break play.
This is a positioning hypothesis to validate, not a claim of market exclusivity.

Prototype and test the experience in Python first. A Steam release is a future
target. A language or engine change is an option, not a prerequisite or a current
commitment. Online services remain design ideas until the offline experience is
proven.

This roadmap describes future targets, not features already implemented or a
dated delivery promise. Unchecked items require implementation and validation.

## Differentiation priorities

1. **Map understanding at a stated exposure.** Make accuracy, task type, coverage,
   and uncertainty visible. Explore the actual shape of performance, including
   islands and gaps, without assuming a circle or another predefined boundary.
2. **Help players compare their setups.** Connect monitor and viewing-distance
   profiles to geometry-aware tests and readable before/after results.
3. **Make tests reproducible and shareable.** Use portable definitions with explicit
   task, sampling, timing, and version information. Explain compatibility limits.
4. **Make the evidence inspectable.** Preserve raw trials and show timing quality,
   sample counts, and confidence rather than reducing every result to one score.
5. **Make returning enjoyable.** Develop Wall Break alongside a distinct benchmark
   experience, with personal progress and useful follow-up tests.

Prioritize work that improves one of these player benefits. A large drill catalog,
public leaderboard, or engine rewrite should not displace the core comparison and
measurement experience before it has been tested with players.

## Current foundation

- Central and peripheral addition questions, calibration, fixed exposure, and
  balanced answers from 1–9. Zero is displayed as Z; Z+Z is excluded.
- Adaptive exploration, whole-screen sampling, and separate Wall Break play.
- Wall Break clearing, revival penalties, side-first target selection, and growing
  priority for available, untried squares near the center.
- Start and advanced menus, pause, saved runs, continuation, extension, and gap filling.
- Heatmap generation, raw results, display metadata, and software timing checks.
- A separate Help section for task mechanics, free eye movement, and interpreting
  results; routine screens stay focused on the task.
- Viewing distance and screen width saved as notes; they do not yet control
  stimulus geometry.

## Principles

- Keep measurement and game scoring distinct. One successful Wall Break answer
  clears a tile but does not establish reliable accuracy at that location.
- Show unmeasured areas and uncertain estimates distinctly from poor performance.
- Describe results as performance on the tested task. Arithmetic includes
  recognition and calculation; it does not isolate vision or establish FPS/RTS skill.
- Treat weak regions as task-specific findings, not diagnoses of visual blind spots.
- Eye movement is free. Alternating central questions return the task to the center;
  the marker is a reference point, not a fixation requirement or measured gaze.
- Keep routine screens focused on the task. Put eye-movement explanations and
  interpretation limits in the dedicated Help section.
- Preserve raw trials, test versions, and setup information so results remain
  interpretable after software changes.
- Keep the app useful offline. Sharing and future uploads should be deliberate.
- Keep gameplay feedback attractive without changing the stimulus conditions of
  a standardized measurement test.

## Phase 1 — Repeatable offline tests and sharing

### Named setup profiles

- [ ] Save, duplicate, rename, and select monitor/setup profiles.
- [ ] Include display dimensions, resolution, refresh rate, viewing distance,
  stimulus settings, and optional notes about brightness, overdrive, HDR, and VRR.
- [ ] Distinguish automatically detected information from player-entered notes.
- [ ] Snapshot the selected setup into each run; editing a profile must not change
  historical results.

### Versioned test definitions

- [ ] Separate the test definition from the player profile, hardware observations,
  session progress, and results.
- [ ] Define a portable schema covering mode, task, question pool, exposure policy,
  calibration rules, coordinates, stimulus appearance, sampling, and question budget.
- [ ] Assign a stable test-definition identifier and record algorithm versions.
- [ ] Preserve compatibility through explicit migrations; explain unsupported
  versions rather than silently substituting different rules.

### Shareable presets and challenges

- [ ] Add offline copy/import challenge codes and exported preset files.
- [ ] Show a readable settings summary before applying an imported code.
- [ ] Validate imports, including size limits, unsupported fields, and invalid values.
- [ ] Keep names, personal results, and local machine details out of challenge codes.
- [ ] Offer “same rules, fresh questions” and “exact seeded challenge.”
- [ ] Explain that adaptive target positions depend on answers, even with matching seeds.
- [ ] Add QR export/import using the same versioned payload when practical.
- [ ] Reserve a future link format; do not require a server for offline sharing.

**Completion check:** a challenge exported on one installation can be imported on
another with the same supported rules, a clear preview, and no private session data.

## Phase 2 — Measurement quality and useful comparisons

### Physical geometry and exposure

- [ ] Add visual-angle coordinates and stimulus sizes using screen dimensions and
  viewing distance, while retaining pixel-based exploratory tests.
- [ ] Provide a guided setup screen with a diagram and input validation.
- [ ] Make comparison intent explicit: equal visual angles versus the same
  screen-relative layout answer different questions about a setup.
- [ ] Record requested exposure, planned frames, measured software timing, and
  whether a shared test's timing could be reproduced on the display.
- [ ] Define how standardized tests handle unreliable trials: replacement,
  exclusion, and transparent reporting, without deleting the raw evidence.
- [ ] Validate physical presentation timing on representative hardware before
  making strong claims about very short exposures or reaction times.

### Benchmark and reporting

- [ ] Add a dedicated benchmark protocol separate from adaptive training and
  Wall Break scoring, with controlled spatial coverage and repeat counts.
- [ ] Offer quick, detailed, and targeted follow-up test lengths.
- [ ] Add confidence/sample-count overlays and distinguish unavailable, untested,
  and measured cells.
- [ ] Preserve irregular performance regions and gaps in map rendering; make any
  interpolation explicit and keep measured observations accessible.
- [ ] Show accuracy and response time separately, including central performance
  and trial-quality indicators.
- [ ] Compare sessions with aligned heatmaps, difference views, and settings changes.
- [ ] Warn when differences in task, exposure, geometry, timing quality, or versions
  prevent a direct comparison; avoid presenting noise as improvement.
- [ ] Add guided A/B setup comparisons, alternating or counterbalancing test order
  and recording breaks to reduce practice and fatigue effects.
- [ ] Build a complete comparison flow: choose a setup question, run matched tests,
  inspect changed regions and uncertainty, then target areas needing more evidence.
- [ ] Run repeatability studies: repeated sessions, multiple players, and multiple
  hardware setups. Use the results to choose meaningful score precision.

**Completion check:** a player can compare two setups or sessions and understand
what changed, what was measured reliably, and which regions need more evidence.

## Phase 3 — Presentation and enjoyable practice

- [ ] Organize the main experience around **Test**, **Play**, and **Compare**.
- [ ] Add concise onboarding explaining exposure, input, and where to find Help.
- [ ] Make heatmaps interactive, with cell details and clear uncertainty legends.
- [ ] Add shareable result cards containing the test identifier, exposure, coverage,
  setup context, and quality summary.
- [ ] Lead onboarding and result previews with the spatial map and a practical
  setup-comparison example; distinguish available features from future targets.
- [ ] Polish Wall Break feedback, transitions, sound, progress, and personal records.
- [ ] Keep decorative feedback outside measured exposure periods in benchmark mode.
- [ ] Offer local challenges and short practice sessions without requiring an account.
- [ ] Explore an optional limited-question Wall Break challenge with its own rules,
  records, and shared preset identity. Standard Wall Break remains unlimited and
  finishes only when the board is cleared, supporting save/continue across sessions.
- [ ] Improve keyboard navigation, input remapping, readable UI scaling, and
  color-accessible result palettes. Record any stimulus changes affecting comparison.
- [ ] Test the experience with FPS and RTS players: comprehension, enjoyment,
  fatigue, session length, and whether results lead to useful decisions.
- [ ] Validate whether players find spatial maps and setup comparisons valuable
  alongside their existing aim or visual-training tools.

**Completion check:** a new player can start an appropriate session, understand the
result, and choose a useful next action without external instructions.

### Optional spoken-number input - future experiment

Planning only; not part of the next milestone. Prototype in Python first as an
opt-in experimental Wall Break option. Keyboard input remains the default.

- [ ] Prototype offline recognition of spoken answers 1-9, with explicit language
  and microphone selection, an input-level meter, and a say-each-number setup check.
- [ ] Evaluate [Vosk](https://alphacephei.com/vosk/) or another small-vocabulary
  recognizer. No dependency is selected yet; benchmark digit accuracy, latency,
  language support, packaging, and model licensing on Windows and Linux.
- [ ] Run audio capture and recognition separately from rendering; verify that
  recognition does not destabilize refresh-aligned exposure timing.
- [ ] Keep keyboard fallback available and retain Space for "couldn't tell"
  initially. Record the input method used for each answer.
- [ ] Tie audio and recognition results to their originating trial. Prevent late
  or duplicate results from answering another question, including across pauses,
  focus changes, and resume.
- [ ] Record speech-onset and recognition-completion timestamps separately, with
  clear timing definitions and limitations. Keep speech and keyboard response-time
  comparisons and records separate.
- [ ] Record recognition quality and ambiguous/unrecognized responses separately
  from ordinary wrong answers. Define their scoring and heatmap treatment;
  confidence alone cannot detect every recognition error.
- [ ] Test accents, microphones, room noise, background speech, and commentary
  while sharing gameplay. Measure substitutions, false activations, missed answers,
  delay, and comfort during long sessions.
- [ ] Record recognizer/model version and spoken language for interpretable results
  and save/resume. Make microphone use explicit; do not retain raw audio by default.

**Decision gate:** define acceptance criteria before testing. Expand beyond the
Wall Break experiment only after recognition errors and timing effects are measured
and acceptable for the intended use. Research comparisons require separate
validation; a working voice-control demo does not establish keypad equivalence.

## Phase 4 — Additional tasks and training validation

- [ ] Prototype symbol and direction recognition to reduce arithmetic demands.
- [ ] Explore motion direction, target identification among distractors, and
  divided-attention tasks relevant to FPS/RTS play.
- [ ] Give every task its own version, calibration, question balancing, and scoring.
- [ ] Keep results from different tasks distinct rather than combining them into
  an unsupported universal “gamer ability” score.
- [ ] Explore optional eye-tracking support; distinguish measured gaze data from
  task results without tracking, without implying that free eye movement is an error.
- [ ] Measure practice effects within the app. Evaluate transfer to external game
  performance before claiming that training improves FPS or RTS skill.

**Completion check:** new tasks provide repeatable, interpretable information beyond
the addition task and are understandable to the intended audience.

### Moving-anchor mode (future experiment)

The current task keeps its alternating reference question at the fixed screen
center. Moving-anchor behavior is not implemented; it would be a separate,
opt-in protocol alongside the fixed-center default.

- [ ] Prototype a separate mode where the reference/anchor moves by configured
  pixel offsets or a repeatable pattern, with other questions placed relative to it.
- [ ] Define when the anchor changes, screen-edge behavior, and whether offsets
  follow a seeded random sequence or a predefined path.
- [ ] Keep eye movement free. An anchor is a task reference, not a measured eye position.
- [ ] Save each question's absolute screen coordinates and the applicable anchor
  coordinates, plus anchor policy, seed, timing, and protocol version.
- [ ] Offer both screen-coordinate maps and maps of distance/direction relative
  to the anchor; make their different meanings explicit in Help.
- [ ] Keep fixed-center and moving-anchor results distinct in comparisons and
  combined maps unless their protocols are explicitly compatible.
- [ ] Validate placement, resume, replay, and map interpretation on Windows,
  Linux, and macOS across screen sizes before enabling it in normal setup.

## Phase 5 — Release readiness and possible port

- [ ] Package an installable Python build for external playtesting without command-line setup.
- [ ] Validate fullscreen behavior, scaling, multiple displays, focus changes,
  save recovery, and timing on a representative hardware matrix.
- [ ] Keep task generation, sampling, scoring, presentation, persistence, and future
  networking separated so they can evolve independently.
- [ ] Create reference sessions and deterministic replay cases for a possible port.
  Specify randomness explicitly if identical sequences must survive a language change.
- [ ] Evaluate engine/language options against measured needs: timing control,
  presentation, packaging, accessibility, maintenance, and Steam integration.
- [ ] If porting, reproduce reference results and revalidate display timing; do not
  assume the new renderer behaves like the Python prototype.
- [ ] Prepare release branding, tutorial, screenshots, result explanations, and a
  Steam-facing description whose claims match the available evidence.
- [ ] Decide which optional Steam features add value, such as achievements or
  cloud saves, after the core offline release is stable.

**Completion check:** the packaged application is understandable, reliable, and
recoverable on supported hardware, with defensible descriptions of its measurements.

## Future online ideas — deferred, not current implementation work

- Public challenge sharing and public scoreboards.
- Private team or community score servers.
- Configurable custom server endpoints for self-hosted services.
- Optional account-linked history and cross-device synchronization.
- Community presets and scheduled competitive challenges.

Prepare portable definitions and results now, but defer server infrastructure,
accounts, authentication, uploads, and public rankings until requirements are clearer.

Before implementing online features, decide:

- What data players explicitly choose to upload, retain, export, or delete.
- How test versions, display conditions, and timing quality determine comparable
  leaderboard categories.
- How server validation, replay checks, and abuse handling work. Locally generated
  scores must not be assumed trustworthy merely because they carry a challenge code.
- How custom servers disclose their destination and requested data before upload.
- Whether offline/self-reported results and verified competitive results need
  separate labels or categories.

## Ongoing regression checks

- [ ] Keep long-run simulations for varied accuracy, asymmetric performance,
  revival penalties, central mistakes, and different board dimensions.
- [ ] Track near-center waiting times only while squares are available.
- [ ] Evaluate side balance both overall and while both sides have eligible targets;
  completing one side legitimately changes the remaining distribution.
- [ ] Verify save/resume preserves board state, waiting history, test settings,
  and deterministic continuation.
- [ ] Keep simulation evidence separate from real-player measurement validation.

## Recommended next milestone

Implement **named setup profiles, versioned offline challenge codes, and a basic
session comparison screen**. Follow with physical geometry and a repeatable
benchmark protocol before developing public rankings or choosing a porting target.

The milestone should demonstrate the intended differentiation: a player can save
two setups, share a test definition, and inspect a clearly labeled comparison of
where performance changed. Initially show pixel-based comparisons honestly; do not
imply physical equivalence until geometry-aware testing is implemented.
