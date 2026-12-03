# Opsis.UI design principles (0.5.0)

## Tokens (one set, `OpsisTokens`; exported in `docs/tokens.json`)
| Group | Tokens |
|---|---|
| Colour | from `IOpsisTheme` (Background, Surface, SurfaceHover, Border, Text, TextMuted, Accent, OnAccent); status colours `Danger / Warning / Success / Info` with a dark, a light and a High Contrast variant (all >= 3:1 on the surface, tested) |
| Radius (px @96 DPI) | small 4, control 8, card 8, pill 14, bar 2 (the Glass theme overrides through `FlatDraw.Radius`) |
| Spacing | 4 / 8 / 12 / 16 / 24; card padding 16; control height 32; row height 32; scroll bar 12 |
| Type (pt) | card title 14 semibold, body 13, sub 12 (muted) |
| Shadow / lift | lift 2 px, blur 8, depth 3, opacity 0 -> 0.32, room around a card 10 px |
| Motion (ms) | hover 150, fast 120, pulse 800, marquee 1400; easing cubic ease-out |

## Rules
1. One focal point per window, one secondary area, a fixed place for the main actions.
2. Colour never carries meaning alone: badges and dialogs always have text and a glyph; a selected list row has a fill, an accent bar and a check mark.
3. A preview is a sample: it never applies a change to the system by itself.
4. An action with consequences says whether it needs Administrator, restarts something, and how to undo it; the confirming button of a destructive action is `ButtonKind.Danger`.
5. Spacing and sizes come from the tokens, are DPI-safe (always `OpsisTokens.Px`) and RTL-safe (strips and rails mirror, accent bars and glyphs move to the start side); 14 languages through `OpsisStrings`.
6. Motion is functional and short. It switches itself off for: Windows "animation effects" off, the app reduce-motion switch (`OpsisMotion.UserReduced`) and High Contrast (where a hovered card gets a 2 px accent outline instead of a lift and no shadow).
7. Keyboard first: every interactive control is reachable with Tab, shows the 2 px accent focus ring, and the pills / list use arrow keys, Home and End.
8. Controls paint with `OptimizedDoubleBuffer`, clear with the parent colour (no antialiased edge lines) and read the theme at paint time (live theme change).
9. Layout changes are checked with snapshots (el / en / ar, 100 / 150 % DPI, light / dark / contrast): `GearWinGalleryTests` writes them to `artifacts/`.
