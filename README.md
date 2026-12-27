# Opsis.UI

Shared WinForms and WPF design system, with separate experimental cinematic tooling.

Shared flat WinForms controls (checkbox, toggle, slider, button, combo, tabs, window chrome) with theme tokens for the Opsis family of applications.

Κοινά στοιχεία διεπαφής και θέματα για την οικογένεια εφαρμογών Opsis.

## Unified public development

This is the public source of truth for Opsis.UI. The owner-authorized 0.7.0 stable core release uses the exact tested WinForms and WPF binaries and canonical design exports. See [release scope and evidence](distribution/0.7.0/README.md). Application production pins and physical acceptance remain separate; optional composition and cinematic R&D are not represented as fully accepted application features. The previous private development repository remains retained under the existing owner hold.

## Build and test

Requires the .NET 11 SDK on Windows.

```powershell
dotnet test tests/Opsis.UI.Tests/Opsis.UI.Tests.csproj -c Release -m:1
dotnet run --project tests/Opsis.UI.Wpf.Smoke -c Release
```

## Compatibility

`AssemblyVersion` stays `0.1.0.0`, so applications built against an earlier copy still bind. Hosts and plugins must load the same DLL: update the host first, then its plugins.

- Design rules: [docs/DESIGN-PRINCIPLES.md](docs/DESIGN-PRINCIPLES.md)
- Integration: [docs/OPSIS-UI6-INTEGRATION.md](docs/OPSIS-UI6-INTEGRATION.md)

## License

MIT, see [LICENSE](LICENSE).

## Optional Composition/Glass development

The existing Signature Glass source is reconciled on `integration/r3-glass-composition`, based on the unified public candidate. It extends GlassState, GlassManager and existing controls, not a second production engine. The OPSIS host still owns its existing GlassService/legacy backend. Do not activate both backends for one HWND; this branch is a migration candidate, not an installer or release. No consumer DLL pin changes. Native lifecycle CI (including WARP) is not physical GPU or interactive host certification.
