# Opsis.UI 0.6.1 - stable .NET 11 distribution

Version policy: 0.6.0 = .NET 10. 0.6.1 = .NET 11. Never install this DLL in a .NET 10 application. No .NET 10 build of 0.6.1 is supported.

This is the exact Windows-tested WinForms DLL from Opsis.UI-public source 841bd9ac6ba26fd40cd3568a45066c66815f6a91, CI 47510974721 and compatibility CI 47540057480. No rebuild or binary modification was performed.
AssemblyVersion 0.1.0.0; FileVersion 0.6.1.0.

For .NET 11 applications: verify SHA-256, replace the existing reference DLL in the application source, build and run the application's own tests. For host/plugin installations, upgrade the host and all plugins coherently; keep one assembly identity and identical binary bytes, and validate packaged and loaded copies. Retain the previous DLL for rollback. Do not copy this DLL into a Windows system folder.

WPF and Composition packages require their own certification. The WinForms certificate does not guarantee every application or installer without its own tests.

Source and evidence:
https://github.com/gs-applabs/Opsis.UI-public/commit/841bd9ac6ba26fd40cd3568a45066c66815f6a91
https://github.com/gs-applabs/Opsis.UI-public/actions/runs/47510974721
https://github.com/gs-applabs/Opsis.UI-public/actions/runs/47540057480

MIT license included.
