# Visual QA Cadence & Troubleshooting Guide

Do **not** judge pixel-art 3D video quality from terminal exit codes alone. Always inspect rendered PNG contact sheets and extracted encoded frames.

---

## 1. Mandatory Visual QA Cadence

1. **Before Coding (`extract_reference_frames.mjs`):**
   - Inspect `1 FPS` full reference strip + `3 FPS` targeted windows around every cut and rapid motion.
   - Verify exact cut timestamps (`±0.05 s`) so transitions never lag behind the reference rhythm.
2. **During Development (`render-runner.mjs --preview`):**
   - Generate `preview_sheet.png` (20+ chapter key moments) plus targeted **8-frame high-FPS action sheets** for every fast action (cuts, drops, pours, tosses, climax hold, loop wrap).
   - Inspect `wrap.png` (last 4 frames + first 4 frames) visually: camera, plate, steam/particles, and shadow state at `FRAMES - 1` -> `0` must match seamlessly when looping.
3. **After Full Encode (`verify_replica.mjs`):**
   - Run automated `Loop check: { wrap: true, repeat: true, moves: true }` and require `0` browser/console errors.
   - Run `verify_replica.mjs` for `ffprobe` stream specs (`yuv420p`, exact FPS/frame count/duration), zero WAV clipping, and extract verification PNGs directly from the final MP4 (`--extract-at`) to confirm the encoded video matches the preview.
4. **Side-by-Side Comparison (`make_side_by_side.mjs`):**
   - Render a synced side-by-side comparison MP4 and inspect key timestamps at 1 FPS / 3 FPS against the reference.

---

**Release gate:** These checks support, but never replace, the [mandatory visual sign-off](visual-signoff.md). Only the signed encoded candidate may be published via the skill publisher. Sparse sheets cannot prove collision or occlusion coverage.

## 2. Symptom -> Root Cause -> Proven Fix

| Symptom in Rendered Frames | Root Cause | Proven Fix |
| :--- | :--- | :--- |
| **Scene feels tiny / generic tabletop view** | Camera authored from prose without measuring ref fill ratio (`el ~ 55 deg`, pulled back) | Measure ref container width (`68-82%`) and pitch in `shot-spec.json`; lock spherical `[target, az, el, dist, fov]` per shot. |
| **Organic props look like abstract eggs/pebbles** | Built directly from unshaped `SphereGeometry` / `CylinderGeometry` primitives | Compose multi-part silhouettes (curved arms, layered extrusions, tapered lathes, vertex-displaced custom meshes) + `setOutlineGroup`. |
| **Articulated tool breaks into floating parts** | Tool halves animated separately in world coordinates | Mount both halves onto one mechanical hinge pivot `Group` and rotate children locally around the pin. |
| **Vessel rims disappear / objects float** | Camera zoomed too close so container borders clip outside viewport | Pull `dist`/`fov` back until full vessel rim fits within `68-82%` width, or raise `targetY` gently. |
| **Drop speed looks fake / slow floaty drift** | Linear `lerp(yStart, yEnd, u)` over drop duration | Replace with `gravityDrop(dt, yStart, yFloor, { g: 18, restitution: 0.18 })`. |
| **Swirl looks like a washing machine or fake wiggle** | Spinning items around self-origin or `sin^2` horizontal slide | Orbit item group around vessel center (`rotation.y`), push outward via `centrifugalRadius`, keep pieces non-overlapping (`scale`), and counter-orbit opposite props. |
| **Bowl or lid clips through table or lower pot** | Vessel rotated around origin without lifting center above rim radius | Apply `clampVesselAboveFloor(y, tiltX, tiltZ, outerR, halfH, floorY)`; for bowl-to-pot dumps, elevate `bowlGroup` cleanly above pot rim before tipping. |
| **Contents pierce through tilting bowl walls** | Pieces positioned with hardcoded world offsets instead of bowl bounds | Solve collisions in bowl-local coordinates (`resolveCollisions`), convert via `bowlGroup.matrix`, and use a two-phase lip slide -> world free-fall on dump. |
| **Pour stream passes straight through bottle/bowl body** | Pour origin hardcoded in world space instead of tracking tilted vessel mouth | Call `vessel.updateMatrixWorld(true)`, compute `lipWorld` and `neckDir` via `matrixWorld`, add recessed mouth disc on Layer `1`, and route a 4-point `CatmullRomCurve3`. |
| **Liquid/sauce vanishes abruptly when food drops in** | Pool hidden unconditionally at drop timestamp or on a toggle | Keep pool visible and bubbling across all drop cues, then shrink/lower it gradually (`1.0 -> 0.38`) in lockstep with solid coating `sauce: 0 -> 1` during tosses. |
| **New green/red/orange prop turns grey or muddy teal** | New material RGB missing from `createPixelRenderer` `palette` LUT | Append a 4-5 step color ramp for the new prop into `palette` while keeping all existing swatches untouched. |
| **Curved cup logo/text looks squished or backwards** | Texture W/H aspect mismatch vs cylinder arc, or wrong `thetaStart` | Match `canvasW / canvasH = (radius * thetaLength) / height` and center `thetaStart` on camera `azRad - thetaLength/2`. |
| **Phantom tools or stray props pop in mid-shot** | State from an earlier shot left visible, or non-deterministic `t` branching | Reset every subset `visible = false` and rotation `(0,0,0)` in `hideAllSubsets()` before posing the active shot; delete unused props completely. |
| **Cut transitions lag 0.3–0.5s behind reference** | Station `at` timestamps guessed instead of measured from frame sheets | Align `chapters[].at` and cues directly to measured `ref_range` timestamps in `shot-spec.json`. |
| **Pixel art edges look blurry or smudged in MP4** | FFmpeg bilinear scaling or H.264 deblocking enabled | Always encode with `scale=W:H:flags=neighbor` and `-x264-params no-deblock=1`. |
| **Non-deterministic frame flicker during PNG pipe** | `Math.random()` or cumulative frame state (`pos += vel`) used inside render loop | Replace all RNG with seeded deterministic `rng(seed)` and compute all transforms purely from `(t)` / `frame`. |
| **Spoon/shell looks hollow or disappears from top angles** | Single-sided open `SphereGeometry` shell gets backface-culled | Author closed double-walled `LatheGeometry` profile + continuous `ExtrudeGeometry` handle anchored inside rim. |
| **Pour stream clips through bowl upper side wall** | Stream starts from low inner point dropping straight down through outer rim | Use `makeHighCrestPourPath` so stream arcs up and over `lipCrest` above rim torus before ballistic fall (`renderOrder = 4`). |
| **Uncut extruded log shows pre-cut lines / neighbors split** | Individual slices rendered before blade arrives or all rows shifted equally | Keep uncut portion as one seamless scaled mesh (`remCount / total`) and reveal individual slices only behind completed cuts. |
| **Spreading coins/chunks pass through each other** | Unsorted linear start->target lerp with no minimum spacing check | Assign slots with `pairNonCrossing` and run `separateCircles2D` every transition frame. |
| **Shader state bleeds between out-of-order QA frames** | Custom `ShaderMaterial` uniforms (`sear`, `cooked`, `dim`) mutated conditionally without reset | Reset every shader uniform explicitly inside `hideAllSubsets()` at the start of every `pose(t)`. |
| **Vertex-colored mesh renders dark or washed out** | Linear vertex colors sampled directly into sRGB shader pipeline | Declare `attribute vec3 color;` (no `vertexColors: true`) and apply `pow(max(vColor, 0.0), vec3(1.0 / 2.2))` before dithering. |
| **Windows `EXDEV` cross-drive rename failure on encode** | `pending.mp4` written in `%TEMP%` (`C:\`) and renamed to workspace output (`E:\`) | Always place the temp pending MP4 inside `dirname(out)` on the same drive. |
