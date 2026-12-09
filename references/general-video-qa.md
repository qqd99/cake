# General Video QA Rules

Apply these rules to every video. Use the checks that fit the shot and the intended style. A deliberate visual effect is not a defect, but it must read as deliberate in the final export.

## Rules for every shot

- **Animate making and preparation hands-free.** Omit visible hands and forearms, including stray pixels, shadows, and reflections. A deliberately floating knife may cut without a visible hand. Keep its motion controlled: align the blade with the cut, show the cut only on contact, and lift it clear before rotating. The knife must not clip through unrelated objects.
- **Nothing clips through anything else.** Unrelated solid objects must not interpenetrate: check characters, body parts, props, set pieces, and the camera. Intentional contact or penetration is allowed only where the action calls for it. Check the full motion path, including rotation and frames between key poses. In 3D, use a second view or a swept collision check when the camera hides contact. In 2D, verify layer order and masks; silhouettes can overlap without a collision.
- **Contact must look supported.** Objects touch the surface or actor carrying them. Keep planted feet fixed, grips attached, and supported objects at the right height. No unintended hovering, sliding, sinking, or jumping between attachment points. Deliberate tool flotation in a hands-free shot is not a support error. When a grip releases, the object continues from the position and motion it had at release.
- **Movement follows the action.** Orient tools and objects in the direction they work. Approach, make contact or release, show the result, then recover. Avoid unexplained reversals, snapping, or motion that starts and stops without a cause. Use speed and easing to show weight unless the style deliberately says otherwise.
- **One cause, one visible result.** An object splits, opens, deforms, or changes state only when the corresponding action reaches it. Separate pieces follow distinct paths and must not pass through each other. Preserve scale, proportions, shape, and identity unless the shot shows why they change.
- **Contents have a source and destination.** Show material leaving the correct edge or opening, traveling continuously, and arriving at the receiver. Keep any coating or attached piece anchored until it detaches. As contents move, update the source and destination consistently; nothing appears, disappears, or refills without explanation.
- **Keep continuity across frames and cuts.** Track visibility, placement, orientation, contents, and depth order. Remove all traces of excluded elements, including stray limbs, shadows, and reflections. No unintended duplicate, missing, or flickering objects; no sudden proportion changes or layer swaps.
- **Make the action readable.** Keep important contact, motion, and results in frame and unobstructed by text or foreground objects. Check viewing size, camera stability, and cut timing. If audio is present, line up impact sounds and other action cues with the visible event.

## Rendering and loop regressions

- **Opaque props must block what is behind them.** An opaque shell, tool or ingredient must hide background rims, outlines, and set edges in both the color and depth/outline passes. To diagnose false transparency, preview the moving prop against a high-contrast edge and inspect the encoded frames. In 3D, keep the prop in the depth pass even if its own outline is disabled; mask the stroke, not the occluder. In 2D, apply the same foreground mask to every behind-prop pass.
- **Material edges must read correctly.** Keep naturally matte foods matte. Use grain color, shade and texture for detail rather than dark contours on every grain, glossy bands, or dish trim crossing the food silhouette. Remove stray interior lines without flattening useful silhouettes.
- **An opening must show the correct pieces.** Start with the intact shape, cut or crack at the action, then move the distinct pieces apart without visible gaps before contact or interpenetration after. If a shot depicts opening an egg, show two visibly opaque shell halves with defined rims and an opening for the contents; check before, during and after the split.
- **Branding must be readable at phone size.** Put the supplied avatar and handle on a clear, in-world surface, not a cuttable screen footer. On a round dish, curve the handle along the visible rim, size it so it can be read at delivery scale, and keep food and utensils from covering it throughout the hero shot. Check the actual exported view and lighting.
- **A picture loop must keep moving.** Start with a readable action or subtle subject/camera motion immediately and carry visible motion through the closing shot. Avoid an unintended freeze at either end, even if a HUD animates. Compare the first and last runs on the dish/action crop and scrub the wrap at native cadence. Match pose, lighting, camera and in-world credit across the boundary, without duplicating the end frame.

## Before delivery

1. **Plan the risky moments.** List interactions, occlusions, entrances, exits, state changes, and transitions. Establish approach, contact or release, and recovery poses before rendering.
2. **Review the exported file.** Watch at normal speed, then step frame by frame around risky moments and cut points. Check the end-to-start transition if the video is meant to loop.
3. **Fix and confirm.** Log the timecode, affected objects, failed rule, and correction. Re-export and inspect the same span plus neighboring frames. Report unverified checks as unverified, not passed.
