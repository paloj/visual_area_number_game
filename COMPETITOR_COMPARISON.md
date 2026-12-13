# Competitor comparison and product positioning

Research date: 2026-11-29

This comparison uses official product pages and documentation reviewed on the
date above. It is not a hands-on evaluation, an exhaustive market survey, or
independent verification of advertised training benefits. Availability and
features can change. Features not mentioned in these sources are unknown, not
confirmed absent.

See [ROADMAP.md](ROADMAP.md) for implementation priorities derived from this review.

## Closest task and product comparisons

| Product | Documented offering | Overlap with this project | What to investigate |
| --- | --- | --- | --- |
| [BrainHQ — Double Decision](https://support.brainhq.com/hc/en-us/articles/201141175-Double-Decision) | Briefly presents a central vehicle and peripheral sign; players identify the vehicle and locate the sign. | Closest task concept: central attention combined with peripheral information processing. Its stimuli appear simultaneously; our addition questions alternate. | Difficulty progression, explanations, exposure adjustment, and how useful-field-of-view results are communicated. |
| [Optics Trainer](https://www.opticstrainer.com/eye-tracking/) | Short games covering peripheral awareness, reaction time, multiple-object tracking, and processing speed, with progress tracking; web, mobile, and VR offerings. | Strong product comparison for making visual tasks approachable. Explicitly addresses gamers and athletes as well as other audiences. | Onboarding, short workouts, task variety, progress presentation, and the distinction between practice claims and game-rank claims. |
| [NeuroTracker](https://docs.neurotrackerx.com/support/faq) | 3D multiple-object tracking, including optional additional cognitive or physical tasks. | Distributed attention and peripheral monitoring; the activity centers on tracking moving objects rather than interpreting brief stimuli at mapped locations. | Adaptive challenge, setup instructions, repeatable sessions, and progress over time. |
| [EyeGym](https://www.eyegym.com/products) | Guided visual-training programs and a built-in Personal Trainer feature. Its [methodology description](https://site.eyegym.com/the-unique-methodology/) includes peripheral exercises, tracking, briefly flashed digits, and decision tasks. | Similar visual-performance training audience and progression concept. | Initial assessment, guided routines, session length, and communicating the purpose of each drill. |
| [Catch the Light](https://store.steampowered.com/app/4022260/) | Released on Steam; visual and reading exercises, daily notes, and a non-diagnostic Vision Map. | Direct overlap with visual mapping. Its stated positioning concerns everyday visual practice and visual-field differences rather than competitive gaming. | Map interaction, explanation of limitations, accessibility, and presentation of personal progress. |

## Competitors for the gaming audience

| Product | Documented offering | Relevance to this project |
| --- | --- | --- |
| [Aimlabs](https://store.steampowered.com/app/714010/Aimlabs/) | Free Steam aim trainer with training scenarios, performance analytics, Workshop support, and leaderboards. | Competes for FPS players' practice time. Study benchmark presentation, feedback, community challenges, and routes from a result to the next practice session. |
| [KovaaK's](https://store.steampowered.com/app/824270/KovaaKs/) | Paid Steam aim trainer with scenarios, playlists, customization, map editing, and leaderboards. | Strong reference for reproducible community challenges, player-created content, and long-term engagement. |
| [Eyetrainer — FPS Reaction & Aim](https://store.steampowered.com/app/4222950/Eyetrainer_FPS_Reaction_Aim/) | Steam listing says **Coming soon** as of the research date; advertises tracking, focus, reaction, peripheral exercises, and customization. | Upcoming competitor with closely overlapping FPS positioning. Monitor release and actual capabilities; do not treat advertised performance benefits or timing claims as verified. |

## Proposed differentiation

The product question to center development around is:

**What can you reliably understand across your screen, and how does your setup
change that?**

The opportunity is the combination below, rather than a claim that peripheral
training or visual maps are new. This review did not establish that any competitor
lacks these capabilities, or that the combination is unique.

| Pillar | Intended player benefit | Current foundation | Development still needed |
| --- | --- | --- | --- |
| Spatial understanding maps | See where a briefly shown task can be answered correctly, at a stated exposure. | Location-based addition trials and heatmaps. | Clear uncertainty, repeatable coverage, interactive detail, and task-specific interpretation. |
| Setup comparisons | Explore how monitor choice, seating distance, and stimulus geometry affect results. | Display metadata and optional physical setup notes. | Named profiles, visual-angle geometry, controlled A/B sessions, and aligned comparison views. |
| Reproducible tests | Share a test that other players can understand and reproduce. | Saved session settings and seeded generation. | Portable versioned challenge definitions, import previews, timing compatibility checks, and fixed benchmark schedules when identical positions are required. |
| Transparent evidence | Understand how much to trust a result and where further testing is useful. | Raw trials and software timing flags. | Visible sample counts, confidence estimates, benchmark-quality rules, and repeatability studies. |
| Play alongside measurement | Enjoy returning while retaining meaningful test results. | Wall Break and exploratory test modes. | A clear Test / Play / Compare experience, polished feedback, and distinct game scores and measurement estimates. |

These are product targets. In particular, physical setup notes do not yet drive
stimulus geometry, and a cleared Wall Break tile does not establish a reliable
accuracy estimate for that location.

## Priorities informed by the comparison

1. Make the heatmap and its interpretation the main result, with uncertainty and
   unmeasured regions visible. Preserve irregular shapes and gaps rather than
   assuming a circular or oval performance boundary.
2. Build setup profiles and session comparisons so the app answers practical
   questions about monitor and seating choices.
3. Make test conditions portable through offline challenge codes, then add QR
   sharing and consider links later.
4. Establish repeatable measurement protocols before treating scores as public
   competitive rankings.
5. Polish Wall Break as the repeat-play experience while keeping its progression
   rules separate from standardized measurement.
6. Add task varieties when they answer a useful measurement question, such as
   separating symbol recognition from arithmetic, rather than pursuing a large
   drill catalog as an end in itself.

## Claims and comparison boundaries

- Performance in this app is task-specific; improved results do not by themselves
  establish improved FPS or RTS performance.
- Eye movement is free. Central questions return the task to the center but do
  not require fixation or verify gaze direction. Explain this in Help.
- A weak region is not a diagnosis of a visual blind spot.
- Software frame timing does not prove the physical light output of a monitor.
- Same settings, same seed, same spatial schedule, and equivalent physical exposure
  are different promises. Adaptive answers can change the schedule.
- Do not label the product “first,” “only,” or scientifically validated on the
  strength of this competitor review.

## Follow-up research

- [ ] Try Double Decision, Optics Trainer, and Catch the Light to inspect the
  closest mechanics and reporting; record versions and observation dates.
- [ ] Study Aimlabs and KovaaK's benchmark, sharing, and progress flows hands-on.
- [ ] Recheck Eyetrainer's release status and delivered features.
- [ ] Verify whether the closest products already offer detailed spatial maps,
  physical geometry, setup A/B comparisons, or portable test definitions.
- [ ] Test the proposed positioning with FPS and RTS players before committing
  to a public marketing claim.
- [ ] Refresh this comparison before Steam-page preparation or major scope decisions.
