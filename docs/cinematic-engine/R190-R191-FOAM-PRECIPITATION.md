# R190–R191 — Gerstner crest foam and masked precipitation

R190 adds a bounded crest/compression foam appearance to existing Gerstner mesh rendering, based on the analytic horizontal Jacobian and wave elevation. The existing foam material uses the new label-space sampler, and the mesh uses undisplaced UV labels. Rejects incompatible authored texture overrides. This is instantaneous procedural whitecap shading, not breaking wave physics, foam advection or fluid/solid coupling.
R191 adds seeded, loop-periodic rain and snow to the existing masked natural-phenomenon compositor. Rain streaks and snow particles have separate trajectories, wind, lifetimes and linear-light coloration. Existing ROI, masks, occlusion and count budgets apply. No weather observation, volumetric scattering or precipitation accumulation.
No builds/tests/renders executed; visual, numerical, seam and native GPU parity acceptance remains open.
