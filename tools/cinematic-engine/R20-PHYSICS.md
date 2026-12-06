# R20 — bounded combustion and planar optical transport
R19 actual AnimatedMorphCube fixture failed after 212 successful unit tests on both VMs. The original error was a zero/degenerate tangent following morph projection. R20 retains a valid imported basis where possible; if a pose degenerates, it drops the per-primitive imported tangents and uses the existing generated triangle basis. No fixture/hash alteration. Real fixture regression is now in the unit suite.

New opt-in PlateScene layers:
- combustion: mask, grid_shape, simulation_frames, seed, extinction, opacity. Separate fuel, temperature and soot scalars; one-step temperature-dependent fuel consumption, heat release, cooling, advection, projected velocity, buoyancy and heat-driven emission. Periodic cache crossfade for looping, not periodic physical dynamics. Reduced dimensionless model, no oxygen chemistry or solid walls; palette artistic.
- glass_slab: mask, optics {ior,depth,thickness,background_depth,tilt,focal}. Two actual planar interface intersections, Snell transmission, total internal reflection detection and background plane hit. Invalid/out-of-frame rays preserve background. Not general mesh tracing, not water caustics, no reflection compositing, fixed planar scene. Mask/geometry remain author controlled.

Release scope frozen: no new feature categories. All CPU tests/fixtures, latest full-duration 4K and stable safe runner required for local candidate. Remaining original functionality tracked in REMAINING-GATES.md; no fake 100%. No approved wallpaper replaced; no AMD or AI inference claim.
