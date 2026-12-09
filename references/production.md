# Visual Production Standard

## Non-Negotiable House Look & Golden Reference

Every vertical pixel-art cooking reel MUST adhere cleanly to this exact house look and camera/render pipeline:

- **Golden visual reference:** Inspect `e:\QStuffs\pixel-explainer-reels\src\pork_egg_rice\` (`reel.mjs`, `models.mjs`, `prep.mjs`, `skillet.mjs`, `plate_drink.mjs`) before building new scenes.
- **Bundled canonical templates & assets (`E:\QStuffs\recipe-reel-production\`):**
  - Core renderer & outline pass: `templates/pixel.mjs` (`WIDTH = 270`, `HEIGHT = 480`, `SCALE = 4`, `createPixelRenderer`, `paint`, `glassPaint`, `setOutlineGroup`, `withOutlineCreases`)
  - In-world branding: `templates/branding.mjs` (`loadVideoBranding`) paired with `assets/Avatar.png` (or workspace `refs/watermark/Avatar.png`)
  - Compact top HUD: `templates/hud-primitives.mjs` (`drawCompactHud`, `drawContactCaption`)
  - Deterministic physics & pour math: `templates/physics-helpers.mjs` (`handSnap`, `gravityDrop`, `expDragSpin`, `resolveCollisions`, `clampVesselAboveFloor`, `waveTossState`, `pairNonCrossing`, `separateCircles2D`)
  - Workshop glassware/framing/slicing helpers: `templates/workshop-primitives.mjs` (`createInkHelpers`, `fitCameraEnvelope`, `sliceGeometryZ`)
- **Resolution & FPS (HARD LOCK):** Render at `270×480` internal, upscale **4× nearest-neighbor** (`flags=neighbor`) to `1080×1920`, **60 FPS** (`1920` frames for `32.00 s`), `-x264-params no-deblock=1`. **NEVER** render at 30 FPS or scale with bilinear/lanczos.
- **Camera & Studio Stage (HARD LOCK):** Use **`THREE.PerspectiveCamera(35, WIDTH / HEIGHT, 0.04, 55)`** framed with `fitCameraEnvelope` so the active container stays centered beneath the HUD (~`68–82%` viewport width, `desiredY = -0.08` NDC). Render a **finite cutting board / counter / stove slab** over the **dark radial workshop studio backdrop**. **NEVER** use `OrthographicCamera`, an infinite flat floor plane, or flat shadowless lighting.
- **HUD Rule (HARD LOCK):** Always use **`drawCompactHud`** from `templates/hud-primitives.mjs` (`5×7` pixel bitmap font, cream plate with hazard stripes, step pill + segmented progress bar, `<= 13%` height). **NEVER** draw HUD text with `ctx.fillText` or browser system fonts.
- **Persistent In-World Branding (HARD LOCK):** Mount the supplied `@deconstructia` metal bezel plaque (`branding.makePlate({ width, surface: 'metal' })`) cleanly in **every step** (not just the opening/closing hero), tilted cleanly on the front bench, board, or stove apron where food and utensils never occlude it. Keep removable floating footers off the screen.

---

## Inspect and Plan

1. **Probe & extract the reference video:** Use `scripts/extract_reference_frames.mjs` (`ffprobe` metadata, `1 FPS` full sweep, and `2–3 FPS` on high-motion cuts, pours, flips, and reveals). Inspect the contact sheets directly rather than coding from prose filenames or guesses.
2. **Lock `shot-spec.json` (`templates/shot-spec.schema.json`):** Record exact observed recipe quantities/tools/order, non-overlapping shot timestamps, camera angles (`az_deg`, `el_deg`, `dist`, `fov`), finite hex palette ramps `C`, and `qa_windows`. Keep video timeline timestamps (`timeline.mjs`) independent of musical beats.
3. **Structure the narrative:** Open immediately on the recognizable finished hero (`0.00–1.50 s`), cut idle waiting with crisp cooking compressions (`TIME LAPSE` clock where baking/simmering occurs), deliver tactile prep -> transformation -> plating/drink -> payoff bite, and close on a clean periodic return (`heroReturn`) matching frame `0` with living ambient motion (steam puffs, subtle camera drift) — zero freeze frames or fade-outs.

---

## Model Physical Cause and Effect

- **Pouring:** Animate lift -> tilt -> flow -> stop -> return. Use volume-conserving tilt/level curves and anchor a continuous watertight mesh stream (`Row×Sides` ribbon or `CatmullRomCurve3` tube) cleanly over the physical inner rim lip (`lipCrest`) to the receiving surface — never start a stream below a rim or clip through vessel walls.
- **Glassware & Transparent Liquids:** Use `glassPaint` (`Layer 1`) paired with perspective-tangent `inkLatheGlass` and `inkRing` contours (`createInkHelpers`) so ice cubes and colored syrups remain crisp and visible inside the glass without z-fighting.
- **Solid Slicing & Shells:** Keep raw ingredients unbroken until blade/impact contact, then split into closed solid halves (`sliceGeometryZ`) or solid double-walled opaque shell halves (`makeOpaqueEggShellHalf`) so interiors are sealed and opaque behind-object strokes stay masked.
- **Collision & Clearance:** Enforce vessel inner-radius bounds (`bowlInnerRadiusAt(y)`), `clampVesselAboveFloor`, `pairNonCrossing`, and `separateCircles2D` on tossing, plating, and pickling items. Lift spatulas, spoons, cleavers, and chopsticks cleanly above vessel rims before entering or exiting.
- **Material Edge Contrast:** Keep matte cooked foods (`minced pork`, `ragu`, `rice`, `cookies`) matte and textured with procedural dithering and organic scatter rather than harsh outlines on individual grains or flat unshaded solids.

---

## Review Gates

1. Preview and resolve full-path collisions and nameplate occlusions using [visual sign-off](visual-signoff.md). Check the actual mapped output poses after any retime.
2. Stage the candidate outside the final folder. Run the technical verifier and complete the visual sign-off on the encoded MP4, including native consecutive frames.
3. Use the skill publisher to verify and copy the signed candidate. Never overwrite or bypass an existing final. For audio-only revisions prove the picture packets are identical before reusing visual evidence.
