# R4.1 ULTRA 52C — exact current WPF consumer matrix

The previous run 50450569568 used two divergent, older GearWin revisions. The
diagnostic source row also overwrote the historical vendored 0.6.1 DLL, causing
a real historical-byte assertion to fail. Do not modify the historical package
or suppress its test. Current GearWin supports the explicit external
OpsisWpfDll + certification hash contract.

Required matrix revisions:
- GearWin-7.5-visual: `cd1ebda172654c5393d66d361989b2229e8aa33a`
- Kombos-development: `a7f4ab982e16c463be2920887914a1154ff6b7df`
- HELLENIKA-development: `c42cfaff795b40d3fd9d518f7dde866c1e692bfb`
- PGK-public-development: `2b045d2a3f4ce0c18c14a6f93e8d0932879f652a`
- ENFIA-Pro-current: `7c96268597f5509209f82bd5e76c533cf6b2a001`

The old source/visual runs remain evidence. The two GearWin rows are consolidated
into one required current-source row, with the full existing test project and no
filters or continue-on-error. Existing build/output/hash checks remain. PGK
retains its native reader smoke and fixture; Chronikologio's exact producer
smoke stays pinned separately. A failure in any required row still blocks the
unified distribution. No promotion or binary replacement is authorized.

## 52D/E follow-up
Run 50578785511: WPF producer, HELLENIKA, Kombos and ENFIA passed; GearWin 2893/2899, PGK stopped on explicit file-version admission before native smoke. GearWin current pin advances to 78e10a2. PGK explicitly receives 0.7.0.0 only in the already hash- and manifest-verified producer certification build. Its 0.6.1 production pin, ABI and publish prohibition are unchanged. No gate bypass or binary promotion.
