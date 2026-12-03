# Opsis.UI

Shared flat WinForms controls (checkbox, toggle, slider, button, combo, tabs, window chrome) with theme tokens for the Opsis family of applications.

Κοινά στοιχεία διεπαφής και θέματα για την οικογένεια εφαρμογών Opsis.

## Build and test

Requires the .NET 11 SDK on Windows.

```powershell
dotnet test tests/Opsis.UI.Tests/Opsis.UI.Tests.csproj -c Release -m:1
```

## Compatibility

`AssemblyVersion` stays `0.1.0.0`, so applications built against an earlier copy still bind. Hosts and plugins must load the same DLL: update the host first, then its plugins.

- Design rules: [docs/DESIGN-PRINCIPLES.md](docs/DESIGN-PRINCIPLES.md)
- Integration: [docs/OPSIS-UI6-INTEGRATION.md](docs/OPSIS-UI6-INTEGRATION.md)

## License

MIT, see [LICENSE](LICENSE).
