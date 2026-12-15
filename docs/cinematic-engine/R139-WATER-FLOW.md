# R139 — directional water flow and millrace / waterwheel
Existing `water_surface`, `water_refraction`, `wave_mesh`, wet/dry Bore2D and wake remain unchanged. New explicit `water_flow` layer complements them with travelling photometric detail along an authored polyline. It never warps the background. Seven profiles: faucet, millrace, river, stream, waterfall, fountain, canal. Falling profiles require descending paths and accelerate via a travel-time proxy, not a physical 3D solver. Coprime temporal frequencies keep a full-duration periodic pattern without time reversal. Optional impact mask restricts foam; optional occlusion mask preserves foreground pipes, rocks and structures. Path coordinates are normalized XY in the **visible mask bounding box**, ordered source to outlet. One path per flow layer; use separate masked branches if needed. No automatic extraction or real-world discharge certification.

## Recipe fields
Use an existing PlateScene recipe and SHA-256/provenance/license asset objects as usual:
```json
{
  "mode": "water_flow",
  "profile": "millrace",
  "id": "mill-channel",
  "flow_path": [[0.05, 0.1], [0.4, 0.35], [0.9, 0.85]],
  "cycles": 11,
  "opacity": 0.8,
  "wheel_revolutions": -6
}
```
Add the required hashed `mask` asset; optional `impact_mask` and `occlusion` asset objects. For a wheel, use the existing static_mesh with PBR, shared_depth:true, local geometry centered on axle, `waterwheel_of:"mill-channel"` and `wheel_axis:[0,0,1]`. Its signed integer revolution count comes from the preceding named millrace, phase-locked to the same loop. It is an authored rotational relationship, not fluid torque or speed simulation. No secondary animation engine.

## Source and acceptance
6/6 focused Python tests executed locally on exact source and test Git blobs 7b6516742ebe7f1cd01abb8d1362b1f6bb0f6f00 and a0c75a1ab3eb7affbb71328889e3ca39069346d0. Seven profiles covered for endpoint equality, different half-cycle, unchanged anchors. Also tests path direction, acceleration proxy, impact restriction and wheel parameters. PlateScene wiring is implemented but end-to-end execution and real media not yet verified.

Production acceptance: native/reconstructed 1080p and 4K, 60fps, 30–60s; clear tap jet, waterwheel plus millrace, slow/fast river bends, waterfall with impact/spray, stream/spring, fountain and canal. Verify directional travel, no moving rocks/banks/taps, stable wheel axle, foreground occlusion, no repeated shorter motion, no abrupt seam, real splash/transparent water optics and visual quality. Current code is screen-space material motion and masked foam; full 3D spray/overturning, actual torque and photorealistic output remain pending. No new milestone or final approval.
