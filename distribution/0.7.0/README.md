# OPSIS.UI 0.7.0 — stable library distribution (.NET 11)

Owner-authorized release of the shared WinForms and WPF library and canonical design exports. The binaries are the exact tested bytes from the Windows acceptance run, not rebuilt or renamed older binaries.

- Tested provider source: d96d01df75d681255cb981ecb022971816c794ea.
- Central acceptance: gs-applabs/gs-applabs run 52057591603, commit f484e155d5df0fce530b80121af4ae894bcca01b, artifact 17954818340.
- WinForms: 284/284 tests (including 8 notification tests); ABI 0.1.0.0.
- WPF: all eight smoke markers, 45 render captures, reproducible build; ABI 0.6.1.0.
- Product file version: 0.7.0.0. The stable notification admission logic is shared source compiled in each framework.
- All eight Windows application integration paths passed for their recorded source revisions, including the shared host/plugin runtime. This is not an application installer release.
- The canonical CSS and 16 Media Suite Node tests passed; the Electron runtime-version guard failed before renderer captures. The Media Suite application remains uncertified. Do not claim global run success.
- Optional Composition payload is supplied separately from its earlier exact CI distribution. Composition source was not changed by the notification reconciliation; physical GPU/interactive acceptance and cinematic tooling are outside this stable core library scope.
- Physical monitor/DPI and installer lifecycle acceptance for applications are not established by this release. No consumer production pin is changed here.

Use exactly one common WinForms DLL for a host and its plugins. Use the WPF DLL in WPF consumers; Electron consumes design exports, not a CLR binary. Retain the application's own branding, notification presenter, and persistence.

MIT license. The two archives, manifests and SHA-256 sidecars are generated from the immutable, verified evidence.
