using Xunit;

namespace Opsis.UI.Tests;

/// <summary>Renders every 0.5.0 control (cards at rest and lifted, three button kinds, pills, list, inputs, progress, glyphs, the message box) to PNG, light / dark / high contrast, 100 and 150 %.</summary>
[Collection("ui")]
public class GearWinGalleryTests
{
    private sealed class Card : HoverCard { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Btn : FlatButton { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Nav : PillNav { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Bdg : Badge { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Prog : FlatProgress { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Lst : FlatList { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Txt : FlatTextBox { public float S = 1; public override float ScaleFactor => S; }

    public static IEnumerable<object[]> Cases() =>
        from theme in new[] { "dark", "light", "contrast" } from scale in new[] { 1f, 1.5f } select new object[] { theme, scale };

    [Theory]
    [MemberData(nameof(Cases))]
    public void GearWinGalleryRenders(string theme, float s)
    {
        Sta.Run(() =>
        {
            var prev = OpsisTheme.Current; var hcPrev = OpsisTokens.HighContrastOverride; var mPrev = OpsisMotion.EnabledOverride;
            OpsisTheme.Use(theme == "dark" ? OpsisPalette.Dark : theme == "light" ? OpsisPalette.Light : OpsisThemes.Contrast);
            OpsisTokens.HighContrastOverride = theme == "contrast";
            OpsisMotion.EnabledOverride = true;
            try
            {
                int P(int v) => (int)Math.Round(v * s);
                var panel = new Panel { Size = new Size(P(900), P(640)), BackColor = OpsisTheme.Current.Background };
                var font = new Font("Segoe UI", 9.5f * s);

                Card MakeCard(int x, int y, string title, string sub, bool lifted)
                {
                    var c = new Card { S = s, Location = new Point(x, y), Size = new Size(P(260), P(110)), Font = font };
                    var l1 = new Label { Text = title, AutoSize = true, Font = new Font("Segoe UI", 10.5f * s, FontStyle.Bold), ForeColor = OpsisTheme.Current.Text, BackColor = Color.Transparent };
                    var l2 = new Label { Text = sub, AutoSize = true, ForeColor = OpsisTheme.Current.TextMuted, BackColor = Color.Transparent, Top = P(34) };
                    c.Controls.Add(l1); c.Controls.Add(l2);
                    l1.Location = new Point(c.Padding.Left, c.Padding.Top); l2.Location = new Point(c.Padding.Left, c.Padding.Top + P(26));
                    if (lifted) c.SetHot(true);
                    return c;
                }
                var cards = new Control[]
                {
                    MakeCard(P(8), P(8), "CPU  12 %", "Card at rest", false),
                    MakeCard(P(290), P(8), "Memory  41 %", "Card lifted (hover / focus)", true),
                };
                var clickable = MakeCard(P(572), P(8), "Clickable card", "Tab / Enter", false); ((Card)clickable).Clickable = true;

                var b1 = new Btn { S = s, Font = font, Text = "Secondary" };
                var b2 = new Btn { S = s, Font = font, Text = "Primary", Kind = ButtonKind.Primary };
                var b3 = new Btn { S = s, Font = font, Text = "Danger", Kind = ButtonKind.Danger };
                var b4 = new Btn { S = s, Font = font, Text = "Disabled", Enabled = false };
                var row = new FlowLayoutPanel { Location = new Point(P(8), P(130)), Size = new Size(P(560), P(44)), BackColor = panel.BackColor };
                row.Controls.AddRange(new Control[] { b1, b2, b3, b4 });

                var tabs = new Nav { S = s, Font = new Font("Segoe UI", OpsisTokens.FontBody * 0.75f * s, FontStyle.Bold), Location = new Point(P(8), P(184)), Width = P(420), Style = PillStyle.Tab }; tabs.SetItems(new[] { "General", "Bars", "Look" }, 1);
                var chips = new Nav { S = s, Location = new Point(P(8), P(232)), Width = P(420), Style = PillStyle.Chip, Font = new Font("Segoe UI", 9f * s, FontStyle.Bold) }; chips.SetItems(new[] { "Overview", "Details", "History" }, 0);
                var rail = new Nav { S = s, Font = new Font("Segoe UI", OpsisTokens.FontBody * 0.75f * s, FontStyle.Bold), Location = new Point(P(640), P(130)), Size = new Size(P(220), P(150)), Style = PillStyle.Rail }; rail.SetItems(new[] { "Home", "System", "Network" }, 1);

                var badges = new FlowLayoutPanel { Location = new Point(P(8), P(280)), Size = new Size(P(560), P(36)), BackColor = panel.BackColor, WrapContents = false };
                foreach (var (text, kind, active) in new[] { ("Idle", BadgeKind.Neutral, false), ("Scanning", BadgeKind.Accent, true), ("OK", BadgeKind.Success, false), ("Restart needed", BadgeKind.Warning, false), ("Failed", BadgeKind.Danger, true) })
                    badges.Controls.Add(new Bdg { S = s, Font = new Font("Segoe UI", 9f * s, FontStyle.Bold), Text = text, Kind = kind, Active = active });
                var dot = new PulsingDot { Location = new Point(P(580), P(286)), Size = new Size(P(18), P(18)) };

                var p1 = new Prog { S = s, Location = new Point(P(8), P(326)), Size = new Size(P(300), P(8)), Value = 62 };
                var p2 = new Prog { S = s, Location = new Point(P(330), P(326)), Size = new Size(P(300), P(8)), Indeterminate = true };

                var list = new Lst { S = s, Location = new Point(P(8), P(350)), Size = new Size(P(260), P(150)), Font = font };
                list.SetItems(Enumerable.Range(1, 12).Select(i => "Windows 11 Settings " + i), 2);
                var tb = new Txt { S = s, Location = new Point(P(290), P(350)), Size = new Size(P(220), P(32)), Font = font, Text = "Focused input" };
                var tb2 = new Txt { S = s, Location = new Point(P(290), P(392)), Size = new Size(P(220), P(32)), Font = font, Text = "Read only", ReadOnly = true };
                var tb3 = new Txt { S = s, Location = new Point(P(290), P(434)), Size = new Size(P(220), P(32)), Font = font, Text = "Disabled", Enabled = false };
                var sb = new FlatScrollBar { Location = new Point(P(540), P(350)), Size = new Size(P(12), P(150)), Maximum = 100, LargeChange = 30, Value = 20 };

                var glyphs = new FlowLayoutPanel { Location = new Point(P(8), P(510)), Size = new Size(P(560), P(40)), BackColor = panel.BackColor, WrapContents = false };
                foreach (GlyphKind k in Enum.GetValues<GlyphKind>()) glyphs.Controls.Add(new GlyphIcon { Kind = k, Size = new Size(P(24), P(24)), Margin = new Padding(P(4)) });

                panel.Controls.AddRange(cards.Concat(new Control[] { clickable, row, tabs, chips, rail, badges, dot, p1, p2, list, tb, tb2, tb3, sb, glyphs }).ToArray());
                using var form = Sta.Host(panel);
                form.Size = new Size(panel.Width + 20, panel.Height + 20); panel.Location = Point.Empty;
                Application.DoEvents();
                OpsisMotion.Step(400);

                var dir = Path.Combine(AppContext.BaseDirectory, "artifacts"); Directory.CreateDirectory(dir);
                using (var bmp = Sta.Render(panel)) bmp.Save(Path.Combine(dir, $"gearwin-{theme}-{(int)(s * 100)}.png"));

                using var box = ThemedMessageBox.Create("Delete the selected profile? This cannot be undone.", "Opsis", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, destructive: true);
                box.Location = new Point(-32000, -32000); box.StartPosition = FormStartPosition.Manual; box.Show(); box.UseScale(s); Application.DoEvents();
                using (var bmp = Sta.Render(box)) bmp.Save(Path.Combine(dir, $"gearwin-msgbox-{theme}-{(int)(s * 100)}.png"));
                box.Close();
            }
            finally { OpsisTheme.Use(prev); OpsisTokens.HighContrastOverride = hcPrev; OpsisMotion.EnabledOverride = mPrev; }
        });
    }
}
