using Xunit;

namespace Opsis.UI.Tests;

/// <summary>
/// Draws every control at 100 / 150 / 200 % in both themes (and a right-to-left row) into PNG files under <c>artifacts/</c> next to the test
/// assembly, for a visual check. A real 150 % monitor is still the final word; this checks the scaling code paths, and that nothing is cut off.
/// </summary>
[Collection("ui")]
public class GalleryTests
{
    private sealed class F : FlatCheckBox { public float S = 1; public override float ScaleFactor => S; }
    private sealed class B : FlatButton { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Sl : FlatSlider { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Cb : FlatComboBox { public float S = 1; public override float ScaleFactor => S; }
    private sealed class Tb : FlatTabs { public float S = 1; public override float ScaleFactor => S; }

    public static IEnumerable<object[]> Cases() =>
        from theme in new[] { "dark", "light" } from scale in new[] { 1f, 1.5f, 2f } select new object[] { theme, scale };

    [Theory]
    [MemberData(nameof(Cases))]
    public void GalleryRendersWithoutClipping(string theme, float s)
    {
        Sta.Run(() =>
        {
            var previous = OpsisTheme.Current;
            OpsisTheme.Use(theme == "dark" ? OpsisPalette.Dark : OpsisPalette.Light);
            try
            {
                var font = new Font("Segoe UI", 9.5f * s);
                var panel = new Panel { Size = new Size((int)(700 * s), (int)(330 * s)), BackColor = OpsisTheme.Current.Background };
                var y = (int)(8 * s);
                int Next(int h) { var v = y; y += h + (int)(6 * s); return v; }

                var off = new F { S = s, Font = font, Text = "Unchecked option", RightToLeft = RightToLeft.No };
                var on = new F { S = s, Font = font, Text = "Checked option", Checked = true };
                var mixed = new F { S = s, Font = font, Text = "Indeterminate", ThreeState = true, CheckState = CheckState.Indeterminate };
                var rtl = new F { S = s, Font = font, Text = "RTL checked", Checked = true, RightToLeft = RightToLeft.Yes, Width = (int)(220 * s) };
                var gone = new F { S = s, Font = font, Text = "Disabled", Checked = true, Enabled = false };
                var line = new FlowLayoutPanel { Size = new Size(panel.Width, (int)(34 * s)), Location = new Point((int)(8 * s), 0), BackColor = panel.BackColor, WrapContents = false };
                foreach (var c in new Control[] { off, on, mixed, rtl, gone }) { line.Controls.Add(c); }
                line.Top = Next((int)(34 * s));
                line.Width = panel.Width - (int)(16 * s);

                var primary = new B { S = s, Font = font, Text = "Apply", Primary = true };
                var plain = new B { S = s, Font = font, Text = "Close" };
                var buttons = new FlowLayoutPanel { Size = new Size(panel.Width, (int)(44 * s)), BackColor = panel.BackColor, Left = (int)(8 * s) };
                buttons.Controls.AddRange(new Control[] { primary, plain });
                buttons.Top = Next((int)(44 * s));

                var slider = new Sl { S = s, Width = (int)(300 * s), Height = (int)(26 * s), Left = (int)(8 * s) };
                slider.SetRange(0, 100); slider.Value = 65; slider.Top = Next(slider.Height);
                var sliderRtl = new Sl { S = s, Width = (int)(300 * s), Height = (int)(26 * s), Left = (int)(8 * s), RightToLeft = RightToLeft.Yes };
                sliderRtl.SetRange(0, 100); sliderRtl.Value = 65; sliderRtl.Top = Next(sliderRtl.Height);

                var combo = new Cb { S = s, Font = font, Width = (int)(260 * s), Height = (int)(32 * s), Left = (int)(8 * s) };
                combo.SetItems(new[] { "English", "Ελληνικά", "Deutsch" }, 1); combo.Top = Next(combo.Height);
                var comboRtl = new Cb { S = s, Font = font, Width = (int)(260 * s), Height = (int)(32 * s), Left = (int)(8 * s), RightToLeft = RightToLeft.Yes };
                comboRtl.SetItems(new[] { "العربية", "English" }, 0); comboRtl.Top = Next(comboRtl.Height);

                var tabs = new Tb { S = s, Font = font, Width = (int)(420 * s), Height = (int)(36 * s), Left = (int)(8 * s) };
                tabs.SetTabs(new[] { "General", "Bars", "Look" }, 1); tabs.Top = Next(tabs.Height);

                panel.Controls.AddRange(new Control[] { line, buttons, slider, sliderRtl, combo, comboRtl, tabs });
                using var form = Sta.Host(panel);
                form.Size = new Size(panel.Width + 20, panel.Height + 20);
                panel.Location = Point.Empty;
                Application.DoEvents();

                // nothing may be wider than its row: the check boxes of the first row fit inside the panel
                Assert.True(line.Controls.Cast<Control>().Max(c => c.Right) <= panel.Width, "check boxes are cut off");
                Assert.InRange(rtl.Width - rtl.BoxBounds.Right, 2, (int)(8 * s));   // the box keeps a few pixels of room for the focus ring

                var dir = Path.Combine(AppContext.BaseDirectory, "artifacts");
                Directory.CreateDirectory(dir);
                using var bmp = Sta.Render(panel);
                bmp.Save(Path.Combine(dir, $"gallery-{theme}-{(int)(s * 100)}.png"));
            }
            finally { OpsisTheme.Use(previous); }
        });
    }
}
