# Shot Matching, Framing & Physics Choreography Reference

Guidelines for turning reference-video observation into accurate Three.js camera framing, silhouettes, and physically convincing motion.

---

## 1. Avoiding the "Tabletop Default" Framing Collapse

Real-life short-form videos typically use tight low-angle hero macros and well-framed overhead action shots where vessels/food fill **68–82%** of frame width and main subjects occupy **50–85%** of height below any banner. Writing Three.js code from generic text descriptions ("items tossing in pan") causes two opposite failures:
- **Too pulled back:** Generic 50 deg tabletop view shrinks subjects to 15–25% width.
- **Too tight:** Zooming blindly clips vessel rims off-screen, leaving floating items in empty space.

### Framing Targets to Enforce in `shot-spec.json`
- **HUD ceiling:** Keep top HUD chrome at **`<= 13%`** of frame height (`<= 60 px` on `270x480`), leaving `87%` vertical stage height.
- **Container fill fraction:** Keep primary bowls, pans, trays, and cups at **`68–82%`** of viewport width with full rim silhouettes visible (unless intentionally doing a tight detail macro).
- **Vertical focus center:** Place the focal cluster around **`50–56%`** down the screen (vertically centered in the live viewport below the HUD).
- **High-motion headroom:** When objects jump or toss upward, switch smoothly or cut to a lower-elevation wider-clearance camera (`el ~ 12–18 deg`, raised `targetY`) so flying pieces reach the upper third cleanly **below** the HUD.

---

## 2. Spherical Orbit Camera Parameterization

Represent every shot's camera consistently with 7 numbers:
`[targetX, targetY, targetZ, azDeg, elDeg, dist, fov]`

Conversion to Cartesian camera position:
```js
const a = (azDeg * Math.PI) / 180;
const b = (elDeg * Math.PI) / 180;
camera.position.set(
  x + d * Math.cos(b) * Math.sin(a),
  y + d * Math.sin(b),
  z + d * Math.cos(b) * Math.cos(a),
);
camera.lookAt(x, y, z);
```
Typical reference shot archetypes:
- **Hero / Payoff Macro:** `el = 11–29 deg`, `fov = 28–33 deg`, tight `dist`.
- **Action Stir / Pour / Coat:** `el = 44–56 deg`, `fov = 34–36 deg`, full container rim framed.
- **Overhead Prep / Tray:** `el = 56–72 deg`, `fov = 32–36 deg`, zero limb/prop cropping.
- **Low-Angle High Toss:** `el = 12–18 deg`, `fov = 34–36 deg`, raised `targetY` so pieces soar dramatically without hitting HUD.

---

## 3. Hands-Free ("Invisible Hand") & Articulated Tool Choreography

If replicating human cooking/crafting actions without rendering human hands:
- **Move objects as a human wrist & fingers would**, not with robotic constant-speed slides:
  - Use `handSnap(u)` (tiny negative anticipation pull `0..0.25` -> snappy S-curve impulse `0.25..0.52` -> subtle damped overshoot settle `0.52..1.0`).
- **Parent articulated tools around one mechanical pivot:** Never move two halves/rings/blades independently from world coords; create a pivot `Group`, mount both arms symmetrically inside it, and animate only `arm.rotation` around the pivot pin.
- **True intermediate physical states:** If an object splits (`1 -> 2 -> 4`) or transforms, animate the actual bisecting cut (`whole -> 2 halves -> 4 quarters`) synced to the tool motion rather than popping directly from whole to 4 pieces.
- **Living payoff holds:** On a hero climax (breaking open food, lifting a finished bite), hold the shot for the full beat with gentle continuous micro-pull (`ease`), subtle breathing Y-bob (`sin`), and tiny wrist oscillation (`yaw`/`pitch` `sin/cos`). Never freeze-frame or cut away mid-action.

---

## 4. Physical Motion Rules (`templates/physics-helpers.mjs`)

### A. Orbital Vessel Swirl (Never Linear Back-and-Forth)
- Rotating items in place (`item.rotation.y` alone) or oscillating left/right with `sin^2` looks artificial.
- Instead, orbit items around the vessel perimeter (`spinGroup.rotation.y` across `swirlAngle`), apply outward `centrifugalRadius` push (`+k * u^2`) riding up the curved inner wall (`parabolicWallY`, `parabolicWallTilt`), place contrasting secondary ingredients on the opposite arc or outer tangent, and orbit/tilt the vessel gently opposite the mass.

### B. Free-Fall, Analytical Vessel Bounds & Non-Interpenetration
- **Drops:** Use `gravityDrop(dt, yStart, yFloor, { g: 18, v0, restitution })` so falling chunks accelerate under gravity and give one crisp damped bounce instead of drifting downward at constant velocity.
- **Analytical `innerRadiusAt(y)` containment:** Derive exact piecewise-linear `innerRadiusAt(y)` from each lathe vessel's inner profile. Size pools dynamically from `innerRadiusAt(poolY) - margin` and clamp submerged yolks/chunks above `innerFloorY + halfHeight + margin` so contents never leak out the bottom or side walls.
- **Non-crossing spreads (`pairNonCrossing` + `separateCircles2D`):** Pair starting slice slots to target layout slots with `pairNonCrossing(starts, targets)` and run `separateCircles2D(livePos, { minDist, maxR })` every frame during transitions so medallions never pass through one another or clip vessel walls.
- **Dynamic tool clearance:** Compute pressing/stirring tool heights dynamically from the live surface height (`domeTopY + margin`) rather than fixed Y coordinates so spoons and utensils never stab through rising/flattening domes or underlying ingredients.
- **Floor & dump transfers:** Enforce `clampVesselAboveFloor(y, tiltX, tiltZ, outerRadius, halfHeight, floorY)` and perform bowl-to-pot dumps via hard rim elevation + lip-slide -> world `gravityDrop`.

### C. Intact-to-Progressive Cutting (No Pre-Cut Seams)
- Extrude and render uncut cylinders/loaves as ONE seamless mesh (`makeLog`), never pre-segmented stacks with visible seam rings before the blade arrives.
- During slicing, reveal separate slice meshes **only** behind completed cuts (with non-cancelling cumulative gap offsets `gapBefore - totalGap * 0.5`), keep the remaining uncut portion ahead of the blade as ONE scaled seamless cylinder, leave untouched adjacent loaves whole, and orient the cutter steeply downward (`~0.95 rad`) into `liveSeamZ` so its flat face never clips through cylinder tops.

### D. High-Crest Liquid Pouring (`makeHighCrestPourPath`)
- Keep source liquid strictly horizontal inside the hollow ceramic profile (`innerRadiusAt`) until tilt reaches `pourStartAngle`.
- Never launch a stream directly from a low inner point that pierces the tilted outer rim torus. Route a two-stage curve (`makeHighCrestPourPath`): for `u <= 0.16`, arc smoothly from `lipInner` UP and OVER `lipCrest` (above outer rim torus + `lipPinch`), then descend ballistically to `impactPos` on `renderOrder = 4` with specular glints, splash droplets, and impact rings.

### E. Non-Cooking B-Roll Trimming & Identity Continuity
- When replicating procedural videos for a clean step-by-step reel, splice unrelated atmospheric B-roll out of both the reference audio and comparison video consistently before side-by-side alignment.
- Preserve prop identity across holds and camera pushes: never swap one hero ingredient out for another at the same slot mid-shot without an explicit hand/utensil swap action.

### F. Toss Retention & Absorption
- When dry items drop into a hot sauce emulsion or oil bath, keep the liquid pool visible and bubbling across all drop cues, then shrink/dim/absorb the pool gradually **only during active tossing/coating**, in lockstep with the items' shader coat progression (`sauce: 0 -> 1`).
