---
name: recipe-reel-production
description: Self-contained canonical workflow for vertical 3D pixel-art cooking reels (DECONSTRUCTIA Workshop style) — from reference video frame extraction and non-clipping Three.js replication through Procedural Symphony v2 scoring, cooking Foley sync, seam verification, and single verified _final.mp4 delivery. Also use to surgically revise or rescore an existing recipe reel.
---

# Recipe Reel Production (Canonical Unified Skill)

Canonical folder: `E:\QStuffs\recipe-reel-production\` (junctioned into Antigravity & Codex skill roots, with `music_engine/` junctioned to `E:\QStuffs\procedural_music_generator_final`).

---

## Hard House Style Contract (Non-Negotiable)

Every new reel, reference replication, or visual revision MUST satisfy all of these constraints without exception:

1. **Resolution & Frame Rate:** `270×480` internal -> **4× nearest-neighbor** upscale (`flags=neighbor`, `-x264-params no-deblock=1`) to `1080×1920`, **60 FPS** (`1920` frames for a `32.00 s` seamless loop). **NEVER** encode at 30 FPS or use smooth upscaling.
2. **Camera & Studio Stage:** Always use **`THREE.PerspectiveCamera(35, WIDTH / HEIGHT, 0.04, 55)`** with subject envelope framing (`fitCameraEnvelope` in `templates/workshop-primitives.mjs` keeping active props `68–82%` wide safely beneath the top HUD). Stage actions on a **finite cutting board / counter / stove slab** over the **dark radial workshop studio backdrop**. **NEVER** use `OrthographicCamera` or a giant endless floor plane.
3. **Top HUD Banner:** Always use **`drawCompactHud`** from `templates/hud-primitives.mjs` (`5×7` pixel bitmap font, cream plate with hazard stripes, step pill + progress segments, `<= 13%` height). **NEVER** use `ctx.fillText` or browser system fonts for reel HUDs.
4. **Persistent In-World Branding:** Mount the `@deconstructia` metal bezel plaque (`templates/branding.mjs` + `assets/Avatar.png`, or workspace `src/branding.mjs` + `refs/watermark/Avatar.png`) cleanly in **every step** (not just opening/closing bookends), positioned unobstructed on the front board/bench/stove apron.
5. **Golden Visual Benchmark:** Model material palettes, layered glassware contours (`inkLatheGlass`), rim-attached pours (`makePouringBowl`), mesh slices (`sliceGeometryZ`), lighting, and pacing after `e:\QStuffs\pixel-explainer-reels\src\pork_egg_rice\`.
6. **Music Generator:** Every newly generated soundtrack MUST run `scripts/render_recipe_score.py`, which loads `music_engine/procedural_symphony_v2.py` (default `soft_rhodes` unless another world/preset such as `chip_trance_parallel` or `anime_drift_phonk` is requested). Alternate or hand-authored music generators are prohibited.
7. **Required QA Reads:** Before planning or editing visuals, read [references/general-video-qa.md](references/general-video-qa.md), [references/production.md](references/production.md), [references/universal-outlining-threejs.md](references/universal-outlining-threejs.md), the [motion & geometry QA gate](references/motion-qa.md), and the [mandatory visual sign-off gate](references/visual-signoff.md).
8. **Enforced Motion QA:** Collision, containment, resting contact, trajectory, shape, nameplate and outline rules are enforced by `scripts/motion_qa.mjs` on every frame, not by self-review. Every scene exposes `reel.qa` (see `templates/scene-starter.mjs`) and ships a `qa-spec.json`. `publish_reel.py` refuses any candidate without a passing contract-mode report bound to its SHA-256 and unchanged sources.

---

## Automatic Entry Path

Choose your entry stages directly from the user's request:

- **Path A — Reference Video Provided (Full 2-Step Replication -> Production):**
  Run **Stage 1 (Video Deconstruction & 3D Asset Build)** first using `scripts/extract_reference_frames.mjs`, `templates/shot-spec.schema.json`, `templates/physics-helpers.mjs`, `templates/workshop-primitives.mjs`, `references/shot-and-action-matching.md`, and `references/render-and-pixel-pipeline.md`. Once `--preview` passes zero-clipping QA, continue to **Stage 2 (Loop Packaging, Scoring & Delivery)**.
- **Path B — No Reference Video Provided (Text Brief / Surgical Revision / Audio Rescore):**
  Skip frame extraction. Inspect any existing scene/video target (`ffprobe` + contact sheet) and execute the matching mode below:
  - **New scratch reel:** Design `shot-spec.json` + pure `stateAt(frame)` timeline, build scene assets, score, verify, and publish.
  - **Surgical revision:** List the requested changes and exact affected shots; preserve approved shots outside scope; carry approved audio on picture-only edits or re-render audio if cue timestamps moved.
  - **Audio rescore:** Keep the picture bit-identical (`ffmpeg -c:v copy -map 0:v:0 -map 1:a:0`) against the exact runtime and visible action timestamps, and prove packet identity with `scripts/verify_reel.py --original`.

---

## End-to-End Execution Pipeline

### Stage 1 — Deconstruct Reference & Lock Spec (when replicating a video)
1. Run `node "E:\QStuffs\recipe-reel-production\scripts\extract_reference_frames.mjs" --input "<ref.mp4>" --out "<temp-ref-dir>" --fps 1 --contact-sheet` (plus `--fps 3` on high-motion pours, cuts, and reveals).
2. Inspect every contact sheet directly with `read_file`.
3. Write `shot-spec.json` (validating against `templates/shot-spec.schema.json`) and pure `timeline.mjs` (`DURATION`, `FPS = 60`, `FRAMES`, `cues`, `chapters`, wrapping `stateAt(frame)`).

### Stage 2 — Build Scene, Preview QA & Universal Outlining
1. Build pure deterministic station modules (`stateAt(frame)` / `hideAllSubsets()` / reset shader uniforms per frame) reusing the workspace `src/pixel.mjs` + `src/branding.mjs` when inside `e:\QStuffs\pixel-explainer-reels` (or copying from `templates/` into new projects alongside `assets/Avatar.png`).
2. Follow [references/universal-outlining-threejs.md](references/universal-outlining-threejs.md): `setOutlineGroup` on cohesive assemblies, `withOutlineCreases` for shallow folds, `Layer 0` for opaque outlined solids, `Layer 1` for liquids/particles/glints/`inkLatheGlass` contours (`createInkHelpers`), opaque double-walled shell halves, and `separateCircles2D` / `pairNonCrossing` / `clampVesselAboveFloor` collision safety.
3. Compress into `24–32 s` continuous seamless loop (`hero -> steps -> periodic hero return` with living motion across `N-2..N-1..0..1`).
4. Run `--preview` (`render.mjs --preview` or `templates/render-runner.mjs --preview`) and inspect **every** QA contact sheet (`qa_*.png` + `preview_sheet.png`). Resolve defects before scoring or full encoding. Check actual delivery-frame poses (including after retiming), swept collisions, and delivery-camera nameplate visibility as specified in [visual sign-off](references/visual-signoff.md).
5. Author `src/<slug>/qa-spec.json` (schema `templates/motion-qa.schema.json`; guide [references/motion-qa.md](references/motion-qa.md)) declaring colliders/pairs for every utensil–vessel–food interaction, `contain` profiles for vessel interiors, `rest` rules for food on boards, and nameplate rules. Run `scripts/motion_qa.mjs` (or `render-runner.mjs --qa-spec`) and fix every error in the scene; inspect `motion-flags.png`.

### Stage 3 — Score & Synchronize Foley (`Procedural Symphony v2`)
1. Author `score-plan.json` following [references/sound-and-loop.md](references/sound-and-loop.md) and [references/symphony-score-example.json](references/symphony-score-example.json) — separating music phrase pacing (`beat_anchors` / `target_bpm`) from action-exact Foley `cues` mapped directly to `timeline.mjs`.
2. Render into the next new numbered folder under `out/audio/<N>/`:
   ```powershell
   & "$env:USERPROFILE\miniconda3\python.exe" -B "E:\QStuffs\recipe-reel-production\scripts\render_recipe_score.py" "<src/slug/score-plan.json>" "out/audio/<N>"
   ```
3. Check the JSON report before muxing: `lufs` around `-15.0` LUFS, `true_peak_dbtp <= -1.5`, tiny `export_seam_step`, `abs(last - first half_second_dbfs) < 5.0`, and clean `clock.passed`.

### Stage 4 — Encode Staged Candidate, Verify & Publish Single `_final.mp4`
1. Encode staged candidate in temporary storage (`%TEMP%\<slug>-qa\<slug>_candidate.mp4`), never overwriting the live `_final.mp4` prematurely. Assert `Determinism check: { repeat: true, moves: true }`.
2. Run `verify_reel.py` on the staged candidate:
   ```powershell
   & "$env:USERPROFILE\miniconda3\python.exe" "E:\QStuffs\recipe-reel-production\scripts\verify_reel.py" "<candidate.mp4>" --duration 32 --fps 60
   ```
   Confirm `structure_ok: true`, `errors: []`, expected `video_frames` (`1920`), `decoded_48khz_audio_frames` (`1536000`), and `audio_join.review_recommended: false`.
3. Run motion QA bound to the candidate: `node "E:\QStuffs\recipe-reel-production\scripts\motion_qa.mjs" --root <project> --entry src/<slug>/reel.mjs --spec src/<slug>/qa-spec.json --candidate <candidate.mp4> --out <qa-dir>\motion-report.json`. It must print `PASS [contract]` with `substeps>=4`.
4. Complete the [visual sign-off gate](references/visual-signoff.md) on the encoded candidate: normal-speed review, native consecutive frames for every critical span, alternate views or geometry evidence for hidden contacts, and separate nameplate visibility checks. Record an evidence-backed visual review tied to the candidate SHA-256. Determinism, sparse contact sheets, and technical verification alone do not pass this gate.
5. Run `scripts/publish_reel.py` with `--review` and `--motion-report` to place only the signed candidate in `out/video/final/<slug>_pixel_final.mp4`. Never bypass the publisher by directly copying or encoding to the final folder. A failed or unchecked requirement keeps the reel in review.
6. In the handoff, name the verified file and note what was checked. If sign-off cannot be completed, deliver only a review candidate and name the blocker.

---

## Bundled Index (`E:\QStuffs\recipe-reel-production\`)

- **`music_engine/`**: Junction -> `E:\QStuffs\procedural_music_generator_final` (`procedural_symphony_v2.py` + presets + sound banks)
- **`assets/`**: `Avatar.png` (`@deconstructia` watermark asset)
- **`scripts/`**:
  - `render_recipe_score.py` (Procedural Symphony v2 + Foley driver)
  - `verify_reel.py` (stream, duration, packet identity & loop seam verifier)
  - `publish_reel.py` (requires candidate-specific visual sign-off and a passing motion QA report before writing to final)
  - `motion_qa.mjs` (every-frame collision / containment / rest / trajectory / shape / nameplate / outline gate; `test_motion_qa.mjs` runs its fixtures)
  - `extract_reference_frames.mjs`, `make_side_by_side.mjs`, `verify_replica.mjs`
- **`templates/`**:
  - `pixel.mjs`, `branding.mjs`, `pixel-renderer.mjs`
  - `hud-primitives.mjs` (`drawCompactHud`), `physics-helpers.mjs`, `workshop-primitives.mjs` (`createInkHelpers`, `fitCameraEnvelope`, `sliceGeometryZ`)
  - `scene-starter.mjs`, `render-runner.mjs`, `shot-spec.schema.json`
  - `motion-qa-probe.mjs`, `motion-qa.schema.json`, `motion-qa.example.json`
- **`references/`**:
  - `production.md`, `general-video-qa.md`, `universal-outlining-threejs.md`, `motion-qa.md`, `sound-and-loop.md`, `symphony-score-example.json`
  - `shot-and-action-matching.md`, `render-and-pixel-pipeline.md`, `qa-and-troubleshooting.md`
