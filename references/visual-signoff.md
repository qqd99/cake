# Visual sign-off gate

A deterministic preview, passing stream/audio report, or sparse contact sheet does not prove visual correctness. Stage candidates outside the final folder. Do not present a failed or unchecked candidate as final.

The machine gate comes first: a passing contract-mode `motion_qa.mjs` report for the exact candidate ([motion-qa.md](motion-qa.md)) is mandatory. It enforces collisions, containment, resting contact, trajectory, shape and nameplate visibility on every frame. This self-written review cannot replace it, and a `pass` here never overrides a motion QA error.

## Before encoding

1. List every shot and risky span on the **delivery frame timeline**. Include tool approach, contact, follow-through and exit; releases, cuts, handoffs and animation discontinuities; and props with a path near the nameplate. In a beat retime, check the evaluated poses at the **mapped output frames**, not only the old source-frame grid.
2. Check solids along the **whole motion path** at each affected delivery frame. Include every part of a utensil (tip/blade, neck, shaft/handle), vessel inside and rim, nearby props, food pieces and their initial positions. Use a swept test or extra substeps anywhere a fast/rotating part could pass through another object between frames. Bounds can flag potential collisions; use shape-level checks or a second 3D angle where needed. Document intended contact (e.g. knife into food), and limit it to the right surfaces and frames. For vessel work, confirm clearance in vessel-local space against the floor, walls and rim, and verify tip depth follows the changing food surface.
3. Inspect the actual delivery camera separately for **screen-space occlusion**, even if solids pass clearance. The avatar and handle must stay readable and unobstructed in every shot, including entrances/exits and reframing, at phone size. Check the overlap across the full shot using a camera-space mask or frame-by-frame review; do not infer visibility from world-space distances.
4. Preview the approach, working stroke and lift/exit. Motion must fit the action and show contact and response, not just spin/bob or teleport; avoid sliding, hovering, abrupt jumps, and misplaced pivots. Inspect silhouettes at actual pixel size. A rim should have one intentional outline, not stacked ring/mesh/ID lines; opaque props must hide outlines behind them.

## After encoding, before publishing

- Watch the **entire encoded candidate** at normal speed and replay the end into the start. Extract and review **consecutive native-rate frames** across every critical span and neighboring frames. Include cuts, the loop join, hidden contacts from a preview diagnostic view, and any close pass between a moving object and the plaque. A 1/3/10 FPS subsample, a still-only preview, or player/codec metrics cannot substitute for this. If you cannot watch playback or inspect a required span, leave the candidate in review and report the missing check.
- Record findings with shot, delivery frame/time range and affected parts. Fix each defect, re-encode and recheck the affected and neighboring ranges; confirm full encoded playback and the loop again. Use the exact candidate hash so a re-encode cannot reuse stale sign-off without review. For a strictly audio-only edit of a previously signed picture, visual evidence may be carried forward only after proving identical video packets; cite that verification and repeat loop playback for the new mux.
- Write a JSON review with lowercase SHA-256 from the actual candidate and gap-free shot ranges. All frame ranges are zero-based and end-exclusive. Each check's evidence should identify the method/result and point to real QA output or playback observations (not generic "looked fine"). Each critical span needs its own pass/evidence. When no hidden contact needs a second view, record why. This helper checks completeness and the hash, not whether the review is truthful; never fabricate sign-off.

Minimal example for a single one-second shot; replace all values and evidence with the actual review:

~~~json
{
  "candidate_sha256": "<lowercase SHA-256 of the encoded candidate>",
  "fps": 60,
  "frame_count": 60,
  "playback": {"status": "pass", "evidence": "Normal-speed encoded playback: uninterrupted approach, cut, and lift."},
  "loop": {"status": "pass", "evidence": "Reviewed last four then first four encoded frames; board and camera match."},
  "shots": [
    {
      "id": "slice",
      "start_frame": 0,
      "end_frame": 60,
      "collision": {"status": "pass", "evidence": "Knife/board/ingredient sweep at all 60 output frames plus midpoints; only intended blade contact."},
      "branding": {"status": "pass", "evidence": "Delivery-camera region unobstructed and readable at phone size on all 60 frames."},
      "motion": {"status": "pass", "evidence": "Downstroke separates one slice; blade rises before rotation."},
      "outlines": {"status": "pass", "evidence": "Blade stays opaque and board edge does not draw through it."},
      "encoded_native_frames": {"status": "pass", "evidence": "Reviewed consecutive decoded PNGs in QA/slice-contact, frames 12 through 39."},
      "second_view": {"status": "not_applicable", "reason": "Blade and board contact stay completely visible in the delivery angle."},
      "critical_spans": [
        {"start_frame": 12, "end_frame": 40, "status": "pass", "evidence": "Approach, contact, lift and rotation inspected in consecutive encoded frames."}
      ]
    }
  ]
}
~~~

Run the publisher rather than copying or directly encoding to the final folder:

~~~powershell
& "$env:USERPROFILE\miniconda3\python.exe" -B "E:\QStuffs\recipe-reel-production\scripts\publish_reel.py" "<candidate.mp4>" --review "<visual-review.json>" --motion-report "<motion-report.json>" --duration <seconds> --project-root "<workspace>" --slug "<reel_slug>"
~~~

Append **--check-only** for a dry run. The publisher checks the exact candidate's technical verification, motion QA report (passed, contract mode, ≥4 substeps, candidate hash, unchanged scene sources) and sign-off, copies without re-encoding, and verifies the final. It will not replace a different existing final. Keep earlier material unless the user separately directs its disposition. Keep all QA files and review renders outside the final folder.
