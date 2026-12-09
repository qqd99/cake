# Motion & geometry QA gate

Prose rules about overlapping objects, odd trajectories, broken shapes and nameplate visibility only hold when code enforces them. `scripts/motion_qa.mjs` loads the scene, checks **every frame** (plus substeps for collisions) on the scene graph, and writes a report. `scripts/publish_reel.py` refuses to publish unless that report passed for the exact candidate and the scene sources are unchanged. A hand-written visual review cannot replace this report.

## 1. Scene contract

Expose `reel.qa` next to the existing `globalThis.reel` (see `templates/scene-starter.mjs`):

```js
globalThis.reel.qa = {
  scene, camera, fps: FPS, frames: FRAMES,
  pose(frame),       // everything render() does EXCEPT raster.draw()/HUD; MUST accept fractional frames
  shotAt(frame),     // shot/station id string; a change between frames is treated as a cut
  outlineGroupOf,    // from templates/pixel.mjs or pixel-renderer.mjs
};
```

- Split `render(n)` into `pose(n)` + raster. `pose` must also call `scene.updateMatrixWorld(true)`.
- `pose(n + 0.5)` must produce in-between transforms. Integer-only lookups (`sourceClock[n]`) fail with `pose-ignores-substeps`; interpolate between table entries instead.
- Name every object a rule refers to (`knife.name = 'knife'`). Names must be unique. Unnamed meshes are still checked by trajectory/shape and reported by path, e.g. `Scene/Group#2/Mesh#5`.

## 2. Spec (`qa-spec.json`)

Schema: `templates/motion-qa.schema.json`. Example: `templates/motion-qa.example.json`. Frame ranges are zero-based, end-exclusive.

| Section | What it enforces | Error codes |
|---|---|---|
| `trajectory` | per-frame position step ≤ `maxStep`, rotation step ≤ `maxAngleStepDeg` (spins about a round axis are exempt); accel spikes and visibility pops are warnings | `trajectory-jump`, `rotation-jump` |
| `shape` | finite transforms, non-degenerate scale, world size ≤ `maxWorldSize`, bbox diagonal change per frame ≤ `maxBoxStepRatio` × lifetime max | `shape-invalid`, `shape-degenerate`, `shape-blowup`, `shape-step` |
| `colliders` + `pairs` | penetration depth between declared proxies (`box`, `sphere`, `capsule`) at every substep; `allow` windows need a `reason` | `collision` |
| `contain` | collider sample points stay inside a vessel's interior profile `[[localY, innerRadius]...]` (first entry = floor) | `containment` |
| `rest` | object's lowest point stays on `topOf` support at local `topY` ± `tolerance` (no hover, no sinking) | `rest-gap` |
| `nameplate` | a mesh named `match*` is visible every frame, on screen, below the HUD, ≥ `minVisible` unoccluded (camera raycasts), ≥ `minPixelHeight` tall | `nameplate-missing`, `-offscreen`, `-under-hud`, `-occluded`, `-too-small` |
| `outline.acknowledge` | transparent layer-0 meshes and coincident meshes with different outline groups must be acknowledged with a reason | `outline-transparent-layer0`, `outline-coincident` |
| (always) | determinism, fractional pose | `nondeterministic`, `pose-ignores-substeps` |

How to choose colliders:
- **Utensils:** use a box for the blade or flat part, a capsule for the handle or shaft, and a sphere for a spoon bowl or whisk tip.
- **Vessels:** put a box or capsule around the outside for `pairs`, so outside objects can't pass through the wall. Add a `contain` profile for anything that works inside the vessel: spoon tips, food, whisks.
- **Food on the board:** use `rest`. Use `pairs` between food pieces that must not interpenetrate.
- **Intended contact** (a knife entering food): add an `allow` window that covers only the contact frames, with the deepest penetration you accept and a reason.
- **Deliberate jump cuts** that are not shot changes: list them in `cuts`. Otherwise they show up as `trajectory-jump`.

## 3. Running

```powershell
node "E:\QStuffs\recipe-reel-production\scripts\motion_qa.mjs" --root "<project root>" --entry "src/<slug>/reel.mjs" --spec "src/<slug>/qa-spec.json" --out "%TEMP%\<slug>-qa\motion-report.json" --flags-sheet "%TEMP%\<slug>-qa\motion-flags.png" [--candidate "<candidate.mp4>"]
```

- **During preview:** run it without `--candidate` and fix every error before encoding. Open `motion-flags.png` to see the worst frame of each flagged span.
- **`templates/render-runner.mjs --qa-spec <spec>`:** runs the gate automatically before encoding and aborts on failure.
- **Before publishing:** rerun with `--candidate <candidate.mp4>`, then pass `--motion-report` to `publish_reel.py`.
- **Dependencies:** `three` and `playwright` are found via `REEL_NODE_MODULES`, the ancestors of `--root`, or `%LOCALAPPDATA%\HamsterPixelProof\node_modules`.

The publisher blocks the candidate unless all of these hold:
- `passed` is true and the report has no errors.
- `mode` is `contract`.
- `substeps` is at least 4.
- `fps` is 60 and `frames_checked` equals the candidate's frame count.
- `candidate_sha256` matches the candidate file.
- Every served source file still has the hash recorded in the report. If you edit the scene after QA, rerun the QA.

## 4. Reading the report

`errors`/`warnings` are collapsed spans: `{code, objects, shot, from, to, worstFrame, worstValue, limit, message}`. Fix the scene, not the spec. Loosen a threshold or add an `allow` window only for motion that is intended, and record why.

## 5. Legacy audit mode

If a scene has no `reel.qa`, the tool still runs in `legacy` mode. It captures the scene through a three.js shim, poses each frame with `reel.render(n)`, uses 1 substep, and guesses cuts from camera jumps or a change in which top-level groups are visible. This catches trajectory, shape and nameplate defects in existing reels. Collision rules need named objects. The publisher does not accept legacy reports.

## 6. Limits

- Colliders are only as good as their declarations: undeclared pairs are not tested.
- Doubled or stacked outline lines are only partly linted (coincident bounds, transparent layer-0). Still inspect rims and seams visually.
- Legacy mode cannot sweep between frames. It can also miss beat-retime jump cuts that change the shot content without changing the camera, and those then appear as `trajectory-jump`.
- The report does not prove the MP4 pixels came from this scene. It binds the candidate hash and the source file hashes. The encoded-frame visual review in [visual-signoff.md](visual-signoff.md) is still required.

Tests: `node scripts/test_motion_qa.mjs` runs the fixtures in `tests/motion-qa/fixtures/`. Each fixture reproduces one defect class, and there is one clean reel and one rolling-pin spin that must pass. The script also checks that the publisher blocks a candidate with a missing, failing, stale or source-changed report.
