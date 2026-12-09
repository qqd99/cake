# Universal Outlining Rules for Custom Three.js Pipeline

These rules apply to every outlined mesh, instance, prop, crease, and assembled silhouette in a custom Three.js recipe reel. Inspect the renderer and the scene's outline assignments before making visual edits. Use the project's shared implementation when it satisfies these requirements.

## Geometry buffers

- Sample geometry data with `NearestFilter` for minification and magnification. Disable mipmaps and multisample resolves on packed data. Decode each ID byte with `int(round(texel.a * 255.0))` for alpha or the equivalent expression for its channel.
- Keep the geometry pass in nearest-sampled linear data textures. For the shared WebGLRenderer layout, the first attachment holds view-space normals in RGB and the low ID byte in alpha, with an attached depth texture. A second attachment holds the crease mask, higher ID bytes, and the shared-group flag. Preserve all eight bits of the low byte. Include actual color-pass depth in the visibility check so an opaque prop, including a color-only detail, masks strokes behind it.

## Object identity and creases

- Give separate or overlapping shapes distinct IDs wherever they must read independently. Allocate per-instance IDs for an `InstancedMesh` whose instances read separately. Give the members of one continuous assembly a shared ID to suppress internal seams. Author these choices in the scene. Keep the renderer independent of recipe, food, and prop names.
- Include every mesh that can become the visible surface of an outlined object in the ID pass. Give skin, coatings, caps, and other attached surfaces the same ID as the object when they form one silhouette. Include adjoining support surfaces under their own IDs wherever a contact edge must read. Reserve color-only layers for details that stay clear of those boundaries throughout the motion. A color-only mesh still writes depth, so it can erase a legitimate stroke when it covers either side of an outline comparison.
- Resolve physical clipping with geometry or transforms. Verify the swept path where contact is hidden by the camera. Use ID boundaries only for visual separation.
- Mark shallow structural creases explicitly so they can render when the normal-angle threshold misses them. Use edge attributes and a dedicated mask, or an equivalent independent signal. Keep the mask independent of ID capacity and depth-test it against the visible surface.
- In the Windows pixel-reel workspace, `src/pixel.mjs` allocates IDs for ungrouped meshes and instances. Use `setOutlineGroup(object, group)` for intentional continuity and `withOutlineCreases(geometry, edges)` for structural creases. Edge pairs reference the input geometry's vertex indices.

## Fullscreen pass and verification

- Combine ID transitions, explicit crease pixels, normal discontinuities, and depth jumps scaled to the projected pixel footprint. Give touching surfaces a consistent one-sided boundary. Preserve matte texture and avoid noisy lines from palette dither or the small facets of a unified surface. Write outline ink at full contrast alongside the quantized palette.
- Reproduce missing or unstable edges before editing. Verify each small change through an existing renderer entry point. Sample touching distinct objects, a shared assembly, a marked shallow crease, an occluding surface, and distinct instances when the change affects those cases. Inspect the actual export through contact, motion, and the loop boundary. Record the timecodes and checks that passed, plus anything unverified.
- Use only authorized local tools and outputs. Keep source comments to public contracts, license notices, and verified constraints. The skill grants no permission for new testing APIs, delegation, external writes, merges, or deployment.
