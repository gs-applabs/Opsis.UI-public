# Signature Glass: migration boundary

This is an opt-in extension of Opsis.UI 6 (assembly identity 0.1.0.0), not a second theme or animation engine.

## Use
WinForms: apply `GlassManager.Apply(GlassSettings.CreateSignature())` on the UI thread. Attach ordinary forms with `GlassManager.Attach(form)` only if the host does not already own their DWM attributes. Hosts with live theme adapters should use the existing `ManageTheme = false` contract and resolve their tokens from the shared palette/state. Persist settings in the host; this library does not save on every frame. CSS uses `data-opsis-ui-theme="signatureglass"`; WPF imports the generated signatureglass dictionary.

## Ownership and migration gate
* Existing Opsis.UI: GlassState/GlassManager/GlassBackdrop, GlassPanel, FlatDraw, existing Flat controls, OpsisMotion. Extend these, do not introduce duplicate controls or timers.
* Opsis Desktop: weather/wallpaper content, desktop shell and taskbar, native desktop pane ownership, app activity, policy inputs, settings and resource discovery.
* Future optional GPU backend: extract platform-only composition and pane lifecycle from the existing OpsisGlass implementation after inventorying native dependencies, licensing and ABI; host provides activity and quality ceilings. No desktop capture, shell injection, or Opsis services in the base UI DLL. Do not imply that DWM or bitmap blur provides true per-control GPU refraction.
* Native fallback: layered forms cannot use system backdrop; check HRESULT and restore original client color on failure. Ordinary controls remain opaque/readable. Snapshot blur cache is capped at 262144 pixels per panel.
* Do not copy a new DLL into consumers before Windows build, regression tests, and host/plugin load verification pass. Keep current published assembly version; assign new file/package version at release, not during this draft. Do not force theme changes in apps.

## Release checks
Run existing CI and design exporter; compare WinForms gallery at 100/150/200% DPI, contrast and reduced effects; measure GDI handles and memory over repeated attach/detach and theme changes. Test standalone and hosted plugins against the same DLL. Verify GearWin WPF and web token adapters separately. No consumer deployment or GPU migration is included in this first draft.

## Shared controls and startup integration
- Existing FlatButton, FlatComboBox, FlatToggle, FlatTextBox, FlatToolTip, FlatMenuRenderer, SettingsCard, OpsisMetricCard and OpsisMediaTile reuse FlatDraw's existing GlassState. Native text editing remains opaque for readability.
- For an ordinary WinForms DataGridView, call `OpsisDataGrid.Bind(grid)` once on its UI thread to opt in to shared colours; the grid owns data, selection, sorting and editing. Keep custom cell/column style overrides where required by the app.
- For a standalone executable, create `using var splash = new OpsisSplash(appName, version, logo);` on the UI thread and show it only when startup work is underway. Report actual fraction using `splash.Report(status, fraction)`, or omit fraction when unknown. Close when the host is ready. The image is borrowed, and the host owns its lifetime. Do not show a splash when a plugin loads in another app or on a silent/tray startup. Its brief entrance highlight shares OpsisMotion and stops when hidden or reduced motion is enabled.
- The previous Windows CI run 100 validated all generated design tokens but found a CS0136 variable collision in OpsisMetricCard; the subsequent commit renames the card bounds variable. Retest the complete suite before distributing a DLL.

## Reconstructed optional native backend
The separate `src/Opsis.UI.Composition.Native` and `src/Opsis.UI.Composition` projects now provide a clean implementation of D3D11 + Direct2D + DirectComposition. They are not a binary-compatible replacement for the old Opsis.Glass.dll. No Vortice dependency or old binary is needed. The core Opsis.UI.dll remains unchanged by the optional native dependency.

The backend creates one device and composition context per host UI thread, premultiplied-alpha composition surfaces, rounded tint with specular gradient and rim. A host creates a dedicated same-process, same-thread composition HWND (WS_EX_NOREDIRECTIONBITMAP), then calls renderer.Attach(hwnd) and pane.Render(size, style). Use existing GlassState to set the style; the host must enforce GlassState.Active and policy ceilings and hide/detach when suspended. Do not attach to an HWND already owned by another composition renderer. Dispose each pane before destroying its HWND and dispose the renderer on its creating thread. Device failures return HRESULT and require the host to use its existing DWM/solid fallback.

32 panes max, 4096px per axis, 8M pixels per pane, 16M total; these are logical surface budgets, not guaranteed VRAM limits. WARP is explicitly opt-in for CI, not the normal desktop path. No per-frame polling, no capture, no DLL injection. This initial backend does not sample or refract desktop imagery, does not provide per-control live blur, and does not yet replace GlassService or the legacy desktop pane manager.

Build/test: see .github/workflows/composition-smoke.yml. Native x64 Windows SDK build plus .NET 11 smoke tests real API initialization, draw, resize, duplicate-target rejection and repeated disposal. Hardware acceleration is reported separately from WARP. A hidden-window smoke test is not a screenshot/visual verification. Do not distribute these binaries until both the core and native workflows pass and interactive host integration is verified.

## R2–R4 optical materials and recovery
The native source now uploads a host-provided premultiplied bitmap (up to 1024px per dimension; 4M total source pixels per renderer) and builds Direct2D affine, Gaussian blur and turbulence/displacement effects. These are GPU-capable optical approximations, not ray tracing, HDR, live desktop capture or a measurement of the real optical properties of glass. A specular gradient gives the rim highlight. The host must supply a correctly aligned crop when it wants a refracted wallpaper; no frame source is automatically attached. No extra desktop capture or native injection has been added.

Use CompositionGlassStyle.Blur and Refraction (clamped by native code). CompositionPaneBinding is an optional form/pane lifecycle adapter, with explicit Sync after policy changes, and SubmitBackdrop throttled to 10fps High/5fps Medium per pane. It owns the helper HWND but not the form, renderer, or borrowed images. Subscribe to ActiveChanged to switch foreground color-key mode only after a successful draw; restore fallback before hiding or removing the pane. Dispose all bindings before their renderer. Do not enable both legacy and reconstructed binders on the same form. No consumer project has been switched in this PR.

Device-loss HRESULTs mark the renderer unavailable; explicit TryRecover releases all panes and recreates the device with a five-second retry ceiling. Reattach and re-upload source images after recovery. Smoke coverage now includes upload, optical effects, clear, resize, repeated destruction and the disposed-recovery guard. It does not simulate actual device removal.

R1 Windows CI job 138595753000 completed native compilation successfully; its subsequent managed/runtime step was cancelled by a newer commit. All R2+ features require fresh CI evidence, including visual tests and physical-GPU performance. Do not ship until verified.
