# Render & Pixel-Art Pipeline Reference

Technical specification for achieving crisp, authentic pixel-art 3D renders from Three.js and lossless-looking H.264 integer upscales.

---

## 1. Resolution & Integer Upscaling

Always render WebGL at low integer-divisible internal resolution (`SCALE = 4` default):

| Orientation | Internal Canvas | Scale | Final Output MP4 |
| :--- | :--- | :--- | :--- |
| Vertical 9:16 (Reels/Shorts) | `270 x 480` | `4x` | `1080 x 1920` |
| Landscape 16:9 | `480 x 270` | `4x` | `1920 x 1080` |
| Square 1:1 | `270 x 270` | `4x` | `1080 x 1080` |

**FFmpeg pixel-art upscale & encode flags (mandatory):**
```text
-vf scale=1080:1920:flags=neighbor:out_color_matrix=bt709,format=yuv420p
-c:v libx264 -crf 17 -preset fast -x264-params no-deblock=1
-colorspace bt709 -color_trc bt709 -color_primaries bt709
-movflags +faststart
```
- `flags=neighbor`: Preserves razor-sharp square pixel blocks with zero bilinear haloing.
- `-x264-params no-deblock=1`: Stops H.264's in-loop deblocking filter from blurring hard 1 px ink outlines and Bayer dither patterns.
- **Audio-only iterations:** Once visuals pass QA, swap soundtracks without touching video pixels:
  ```text
  ffmpeg -y -i replica.mp4 -i new_audio.wav -c:v copy -c:a aac -b:a 192k -ar 48000 -map 0:v:0 -map 1:a:0 -shortest out.mp4
  ```

---

## 2. Two-Pass Pixel & Ink Outline Architecture (`templates/pixel-renderer.mjs`)

The renderer separates **surface color quantization** from **silhouette/fold edge detection**:

1. **Pass 1 — `sceneColor` Target (`WIDTH x HEIGHT`, `NearestFilter`):**
   - Renders background gradient quad (`flatPass`).
   - Enables **Layer `0` + Layer `1`** on the camera and draws the 3D scene.
   - Records exact hardware depth into `sceneColor.depthTexture`.
2. **Pass 2 — `geometry` MRT Target (2 color attachments + depth, Layer `0` only):**
   - Disables Layer `1` so color-only decals, translucent liquids, steam particles, and recessed openings do **not** generate black borders or obscure underlying solids' edges.
   - Replaces `scene.overrideMaterial` with `outlineMaterial`: outputs view-space normal, 24-bit `objectId`, shared-group flag, and crease distance (`outlineCrease` vertex attribute).
   - Uses `drawnDepth` comparison (`abs(visibleDepth - gl_FragCoord.z) <= 2.0 / 16777215.0`) so Layer `1` depth-writing opaque surfaces still cleanly occlude outlines behind them.
3. **Pass 3 — `stylize` Fullscreen Post-Pass:**
   - Draws `1 px` `outlineColor` (`palette.ink`) on silhouette boundaries (depth discontinuities), distinct `objectId` contacts (using deterministic ID tie-breaking), `outlineCrease` edges, and sharp concave/convex normal folds.
   - Maps remaining pixels through a precomputed `32x32x32` **weighted-RGB LUT** (`[0.31, 0.50, 0.19]`) picking the nearest 2 swatches in `palette` and mixing them via an ordered `4x4` Bayer threshold matrix (`gl_FragCoord.xy`).

### Key Mesh Grouping & Crease Rules
- **Multi-part cohesive prop** (e.g., vessel + handles, shears arm + handle, crustacean + legs): Call `setOutlineGroup(groupRoot)` once on the parent group so internal parts share one `objectId` and render without noisy internal outline clutter.
- **Repeated instances in an `InstancedMesh`**: Do **not** call `setOutlineGroup` when each instance should outline against its neighbors (`objectId = baseId + gl_InstanceID`).
- **Box/Extrusion fold lines**: Wrap geometry with `withOutlineCreases(geometry, edgePairs)` to force crisp 1 px dark seams along mechanical edges.

---

## 3. Palette LUT Hygiene & Translucent Materials

1. **Every shader color needs palette coverage:** Because the final pass quantizes **every** RGB pixel to the two closest swatches in `palette`, any custom color missing from `palette` (for example, adding a bright green beverage without green swatches) gets snapped to muted grey, teal, or tan.
2. **Append-only palette edits:** When revising a late scene's look, **append** new swatches to `palette` rather than replacing existing ones. Removing a shared warm highlight or cream swatch shifts quantization across earlier scenes in the video.
3. **Layer `1` + `renderOrder` for glass/liquids/decals:**
   - **Submerged solids (ice cubes, fruit, noodles):** Layer `0` (for outlines) or Layer `1` (`renderOrder = 1`).
   - **Translucent glass walls & backlit liquids:** Layer `1`, `transparent: true`, `depthWrite: false`, `renderOrder = 2`. Never rely on coarse 25% `discard` stipple alone for dense liquids when subtle radial/vertical translucency (`alpha ~ 0.55–0.78`) keeps submerged objects readable.
   - **Curved exterior decals & logos:** Layer `1`, `renderOrder = 3`, `side: DoubleSide`.

---

## 4. Curved Surface Decal & UV Math

When placing a 2D pixel-art canvas texture onto a curved cylindrical cup/bowl/jar:

1. **Match pixel aspect ratio exactly** so bitmap fonts do not stretch horizontally or vertically:
   $$\frac{\text{canvasWidth}}{\text{canvasHeight}} \approx \frac{r \cdot \theta_{\text{length}}}{h}$$
2. **Center the arc on the camera azimuth:**
   $$\theta_{\text{start}} = \text{az}_{\text{rad}} - \frac{\theta_{\text{length}}}{2}$$
3. **Check left-to-right readability:** Three.js `CylinderGeometry` maps `u = 0 -> 1` in increasing `theta` (`+X` left-to-right when viewed from `+Z`), and `CanvasTexture` sets `flipY = true` by default (`v = 1` at top). Use `NearestFilter` with `generateMipmaps = false` so 5x7 font strokes stay razor-sharp.
4. **Coplanar rim decals:** Use custom `BufferGeometry` along the vessel lathe profile with `y + 0.018` surface lift, `polygonOffset: true`, `polygonOffsetFactor: -4` to prevent Z-fighting.

---

## 5. Closed Double-Walled Utensils, Vertex-Colored Shaders & Granular Foods

1. **Closed Double-Walled Utensils & Cracked Shells:** Never represent concave scoops, bowls, or split eggshell halves with a single-sided `SphereGeometry` shell — steep camera angles will expose backfaces and make halves vanish or clip. Instead:
   - Author a closed outer -> rim -> inner `LatheGeometry` profile with separate triangle index material groups (`outer`, `rim`, `inner`) and wrap with `setOutlineGroup`.
   - For spoons and spatulas, extrude a continuous side-profile `Shape` handle anchored inside the bowl/blade wall (`ExtrudeGeometry` rotated onto `-Z/+Y`) so the neck never separates into floating rectangles.
2. **Linear-to-sRGB Conversion in Custom Vertex-Colored Shaders:** Three.js `new THREE.Color(0x...)` converts hex swatches to linear RGB in vertex attributes. When porting procedural vertex-colored models into Bayer-dithered `ShaderMaterial`s inside an sRGB pixel pipeline:
   - Declare `attribute vec3 color;` in `vertexShader` (do **not** pass `vertexColors: true`, which duplicates the attribute declaration on `ShaderMaterial`).
   - Convert back to sRGB in `fragmentShader`: `vec3 srgb = pow(max(vColor, vec3(0.0)), vec3(1.0 / 2.2));` before blending raw/cooked states, toon lighting bands, and 4×4 Bayer dithering.
3. **Dense Granular Foods (Rice, Seeds, Crumbs):** Avoid representing cooked rice or crumbs with a bare smooth dome. Layer a golden-angle spiral `InstancedMesh` of elongated 3D oval grains (`Layer 1`, `SphereGeometry` scaled `(1.8, 0.68, 0.88)`) slightly proud of a textured dithered base dome (`Layer 0`), so food reads tactilely without swarming outlines.

---

## 6. 2D HUD Overlay Composition

Composite crisp 2D UI (top step bar, captions, progress segments, callouts) onto the `WIDTH x HEIGHT` 2D canvas **after** `raster.draw()` rather than putting HUD geometry inside the 3D WebGL LUT pass. That guarantees exact 1 px typography in any chosen HUD hex color without perspective distortion or outline bleeding.
