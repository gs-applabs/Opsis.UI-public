using Xunit;

namespace Opsis.UI.Tests;

public class ThemeTests
{
    [Fact]
    public void UseReplacesTheTokensAndRaisesChanged()
    {
        var before = OpsisTheme.Current;
        var raised = 0;
        void Handler() => raised++;
        OpsisTheme.Changed += Handler;
        try
        {
            OpsisTheme.Use(OpsisPalette.Light);
            Assert.Same(OpsisPalette.Light, OpsisTheme.Current);
            Assert.Equal(1, raised);
        }
        finally { OpsisTheme.Changed -= Handler; OpsisTheme.Use(before); }
    }

    [Fact]
    public void NullThemeIsRefused() => Assert.Throws<ArgumentNullException>(() => OpsisTheme.Use(null!));

    [Fact]
    public void BlendMovesBetweenTwoColours()
    {
        Assert.Equal(Color.FromArgb(100, 100, 100), FlatDraw.Blend(Color.FromArgb(0, 0, 0), Color.FromArgb(200, 200, 200), .5));
    }
}

[Collection("ui")]
public class FlatCheckBoxTests
{
    private sealed class Probe : FlatCheckBox { public float Factor = 1f; public override float ScaleFactor => Factor; }

    [Fact]
    public void PaintsOnTheParentBackColor()
    {
        Sta.Run(() =>
        {
            var box = new FlatCheckBox { Text = "Option" };
            using var form = Sta.Host(box);
            using var bmp = Sta.Render(box);
            // the far right of the control is empty space: it must show the parent's colour, not the theme's
            Assert.Equal(form.BackColor.ToArgb(), bmp.GetPixel(bmp.Width - 1, bmp.Height - 1).ToArgb());
        });
    }

    [Fact]
    public void CheckedBoxIsFilledWithTheAccent()
    {
        Sta.Run(() =>
        {
            var box = new FlatCheckBox { Text = "x", Checked = true };
            using var form = Sta.Host(box);
            using var bmp = Sta.Render(box);
            var b = box.BoxBounds;
            Assert.Equal(OpsisTheme.Current.Accent.ToArgb(), bmp.GetPixel(b.X + 2, b.Y + b.Height / 2).ToArgb());
        });
    }

    [Theory]
    [InlineData(CheckState.Checked, true)]
    [InlineData(CheckState.Indeterminate, true)]
    [InlineData(CheckState.Unchecked, true)]
    [InlineData(CheckState.Indeterminate, false)]
    public void HighContrastCheckboxRendersWithWindowsSystemColors(CheckState state, bool enabled)
    {
        Sta.Run(() =>
        {
            var previous = OpsisTokens.HighContrastOverride;
            try
            {
                OpsisTokens.HighContrastOverride = true;
                using var box = new FlatCheckBox
                {
                    Text = "Option", ThreeState = true, CheckState = state, Enabled = enabled
                };
                using var form = Sta.Host(box);
                using var bmp = Sta.Render(box);
                var b = box.BoxBounds;
                var fill = state == CheckState.Unchecked ? SystemColors.Window :
                    enabled ? SystemColors.Highlight : SystemColors.GrayText;
                Assert.Equal(fill.ToArgb(), bmp.GetPixel(b.Left + 3, b.Top + 3).ToArgb());
                Assert.Equal(SystemColors.Window.ToArgb(), bmp.GetPixel(bmp.Width - 1, bmp.Height - 1).ToArgb());
                if (state == CheckState.Indeterminate)
                {
                    var mark = enabled ? SystemColors.HighlightText : SystemColors.Window;
                    Assert.Equal(mark.ToArgb(), bmp.GetPixel(b.Left + b.Width / 2, b.Top + b.Height / 2).ToArgb());
                }
            }
            finally { OpsisTokens.HighContrastOverride = previous; }
        });
    }

    [Fact]
    public void IndeterminateDrawsADashOnTheAccent()
    {
        Sta.Run(() =>
        {
            var box = new FlatCheckBox { Text = "x", ThreeState = true, CheckState = CheckState.Indeterminate };
            using var form = Sta.Host(box);
            using var bmp = Sta.Render(box);
            var b = box.BoxBounds;
            Assert.Equal(OpsisTheme.Current.Accent.ToArgb(), bmp.GetPixel(b.X + 3, b.Y + 3).ToArgb());
            var centre = bmp.GetPixel(b.X + b.Width / 2, b.Y + b.Height / 2);
            Assert.True(centre.R > 200 && centre.G > 200 && centre.B > 200, "white dash in the middle");
        });
    }

    [Fact]
    public void SizeFollowsTheDpiFactor()
    {
        var one = new Probe { Text = "same", Factor = 1f }.GetPreferredSize(Size.Empty);
        var onehalf = new Probe { Text = "same", Factor = 1.5f }.GetPreferredSize(Size.Empty);
        Assert.True(onehalf.Height >= one.Height * 1.3, $"{onehalf} vs {one}");
        Assert.Equal(27, new Probe { Factor = 1.5f }.BoxBounds.Width);
        Assert.Equal(36, new Probe { Factor = 2f }.BoxBounds.Width);
    }

    [Fact]
    public void RightToLeftPutsTheBoxOnTheRight()
    {
        var ltr = new FlatCheckBox { Text = "x", Width = 200, Height = 28 };
        var rtl = new FlatCheckBox { Text = "x", Width = 200, Height = 28, RightToLeft = RightToLeft.Yes };
        Assert.InRange(ltr.BoxBounds.X, 3, 8);          // a few pixels of room for the focus ring and the outline
        Assert.InRange(200 - rtl.BoxBounds.Right, 3, 8);
    }

    [Fact]
    public void SpaceTogglesTheCheck()
    {
        Sta.Run(() =>
        {
            var box = new FlatCheckBox { Text = "x" };
            using var form = Sta.Host(box);
            box.Focus();
            Assert.False(box.Checked);
            Sta.Key(box, Keys.Space);
            Application.DoEvents();
            Assert.True(box.Checked);
            Sta.Key(box, Keys.Space);
            Application.DoEvents();
            Assert.False(box.Checked);
        });
    }

    [Fact]
    public void ThreeStateCyclesThroughIndeterminate()
    {
        Sta.Run(() =>
        {
            var box = new FlatCheckBox { Text = "x", ThreeState = true };
            using var form = Sta.Host(box);
            box.Focus();
            var seen = new List<CheckState>();
            for (var i = 0; i < 3; i++) { Sta.Key(box, Keys.Space); Application.DoEvents(); seen.Add(box.CheckState); }
            Assert.Contains(CheckState.Indeterminate, seen);
        });
    }
}

[Collection("ui")]
public class FlatSliderTests
{
    private sealed class Probe : FlatSlider
    {
        public float Factor = 1f;
        public override float ScaleFactor => Factor;
        public void Down(int x) => OnMouseDown(new MouseEventArgs(MouseButtons.Left, 1, x, 5, 0));
        public void Up(int x) => OnMouseUp(new MouseEventArgs(MouseButtons.Left, 1, x, 5, 0));
        public void Wheel(int delta) => OnMouseWheel(new HandledMouseEventArgs(MouseButtons.None, 0, 0, 0, delta));
    }

    private static Probe Make() { var s = new Probe { Width = 200 }; s.SetRange(0, 100); return s; }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void MouseDownCallbackCannotStartDragAfterInvalidation(bool dispose)
    {
        Sta.Run(() =>
        {
            using var slider = Make();
            using var form = Sta.Host(slider);
            slider.Value = 20;
            int scrolls = 0;
            slider.Scroll += (_, _) => scrolls++;
            slider.MouseDown += (_, _) =>
            {
                if (dispose) slider.Dispose();
                else slider.Visible = false;
            };
            slider.Down(180);
            Assert.Equal(20, slider.Value);
            Assert.Equal(0, scrolls);
            if (!dispose) Assert.False(slider.Capture);
        });
    }

    [Fact]
    public void ValueChangedDisposalSuppressesStaleScrollNotification()
    {
        Sta.Run(() =>
        {
            using var slider = Make();
            using var form = Sta.Host(slider);
            int scrolls = 0;
            slider.Scroll += (_, _) => scrolls++;
            slider.ValueChanged += (_, _) => slider.Dispose();
            slider.Down(180);
            Assert.True(slider.IsDisposed);
            Assert.Equal(0, scrolls);
        });
    }

    [Fact]
    public void HighContrastSliderUsesSystemWindowBackdrop()
    {
        Sta.Run(() =>
        {
            var previous = OpsisTokens.HighContrastOverride;
            try
            {
                OpsisTokens.HighContrastOverride = true;
                using var slider = Make();
                using var form = Sta.Host(slider);
                using var bitmap = Sta.Render(slider);
                Assert.Equal(SystemColors.Window.ToArgb(), bitmap.GetPixel(bitmap.Width - 1, 0).ToArgb());
            }
            finally { OpsisTokens.HighContrastOverride = previous; }
        });
    }

    [Fact]
    public void MouseDownTakesTheFocus()
    {
        Sta.Run(() =>
        {
            var other = new TextBox();
            var slider = Make();
            using var form = Sta.Host(other, slider);
            other.Focus();
            slider.Down(100);
            Assert.Same(slider, form.ActiveControl);
            Assert.InRange(slider.Value, 40, 60);
        });
    }

    [Fact]
    public void KeysMoveByTheDocumentedSteps()
    {
        Sta.Run(() =>
        {
            var s = Make();
            using var form = Sta.Host(s);
            s.Value = 50;
            Sta.Key(s, Keys.Right); Assert.Equal(51, s.Value);
            Sta.Key(s, Keys.Left); Sta.Key(s, Keys.Left); Assert.Equal(49, s.Value);
            Sta.Key(s, Keys.PageUp); Assert.Equal(59, s.Value);
            Sta.Key(s, Keys.PageDown); Assert.Equal(49, s.Value);
            Sta.Key(s, Keys.Home); Assert.Equal(0, s.Value);
            Sta.Key(s, Keys.End); Assert.Equal(100, s.Value);
        });
    }

    [Fact]
    public void ArrowsAreMirroredInRightToLeft()
    {
        Sta.Run(() =>
        {
            var s = Make();
            s.RightToLeft = RightToLeft.Yes;
            using var form = Sta.Host(s);
            s.Value = 50;
            Sta.Key(s, Keys.Left); Assert.Equal(51, s.Value);
            Sta.Key(s, Keys.Right); Assert.Equal(50, s.Value);
            Assert.True(s.ThumbX < s.Width / 2f + 1 && s.ThumbX > s.Width / 2f - 1);
            s.Value = 100;
            Assert.True(s.ThumbX < 20, "maximum is on the left in RTL");
        });
    }

    [Fact]
    public void WheelMovesOnlyAFocusedSlider()
    {
        Sta.Run(() =>
        {
            var s = Make();
            var other = new TextBox();
            using var form = Sta.Host(other, s);
            other.Focus();
            s.Value = 50;
            s.Wheel(120);
            Assert.Equal(50, s.Value);
            s.Focus();
            s.Wheel(120);
            Assert.Equal(51, s.Value);
            s.Wheel(-240);
            Assert.Equal(49, s.Value);
        });
    }

    [Fact]
    public void ValueChangedIsRaisedOnlyForRealChanges()
    {
        var s = Make();
        var count = 0;
        s.ValueChanged += (_, _) => count++;
        s.Value = 10; s.Value = 10; s.Value = 500; s.Value = 500;
        Assert.Equal(2, count);
        Assert.Equal(100, s.Value);
        s.SetRange(0, 100);
        Assert.Equal(2, count);
    }

    [Fact]
    public void SmallChangeSetsTheWheelAndArrowStep()
    {
        Sta.Run(() =>
        {
            var s = Make();
            s.SmallChange = 5;
            using var form = Sta.Host(s);
            s.Value = 50;
            Sta.Key(s, Keys.Up);
            Assert.Equal(55, s.Value);
        });
    }

    [Fact]
    public void ThumbScalesWithDpi()
    {
        // The control height scales with DPI as it does in a real host (26 px at 96 dpi); since 62d602b the thumb
        // radius is capped at half the height, so a 2x thumb needs a 2x tall control.
        var one = new Probe { Width = 200, Height = 26, Factor = 1f };
        var two = new Probe { Width = 400, Height = 52, Factor = 2f };
        one.SetRange(0, 100); two.SetRange(0, 100);
        Assert.Equal(7f, one.ThumbX);
        Assert.Equal(14f, two.ThumbX);
        // a control that is too short for its scaled thumb keeps the thumb inside it
        var short2 = new Probe { Width = 200, Height = 26, Factor = 2f };
        short2.SetRange(0, 100);
        Assert.Equal(13f, short2.ThumbX);
    }
}

[Collection("ui")]
public class FlatComboBoxTests
{
    [Fact]
    public void SetItemsDoesNotRaiseButSelectionDoes()
    {
        var combo = new FlatComboBox();
        var count = 0;
        combo.SelectedIndexChanged += (_, _) => count++;
        combo.SetItems(new[] { "a", "b", "c" }, 1);
        Assert.Equal(0, count);
        Assert.Equal("b", combo.SelectedItem);
        combo.SelectedIndex = 2;
        combo.SelectedIndex = 2;
        Assert.Equal(1, count);
        combo.SelectSilently(0);
        Assert.Equal(1, count);
        Assert.Equal(0, combo.SelectedIndex);
    }

    [Fact]
    public void SelectingByTextAndByIndexAgree()
    {
        var combo = new FlatComboBox();
        combo.SetItems(new[] { "x", "y" }, "y");
        Assert.Equal(1, combo.SelectedIndex);
        combo.SelectedItem = "x";
        Assert.Equal(0, combo.SelectedIndex);
        combo.SetItems(Array.Empty<string>(), -1);
        Assert.Null(combo.SelectedItem);
    }

    [Fact]
    public void RefreshCanUseExistingItemsWithoutLosingThemAndInvalidIndexIsNormalized()
    {
        using var combo = new FlatComboBox();
        combo.SetItems(new[] { "a", "b", "c" }, 1);
        var changes = 0;
        combo.SelectedIndexChanged += (_, _) => changes++;
        combo.SetItems(combo.Items, 2);
        Assert.Equal(new[] { "a", "b", "c" }, combo.Items);
        Assert.Equal("c", combo.SelectedItem);
        Assert.Equal(0, changes);
        combo.SetItems(combo.Items.Reverse(), "b");
        Assert.Equal(new[] { "c", "b", "a" }, combo.Items);
        Assert.Equal("b", combo.SelectedItem);
        combo.SelectedIndex = 99;
        Assert.Equal(-1, combo.SelectedIndex);
        Assert.Null(combo.SelectedItem);
        combo.SelectedIndex = -2;
        Assert.Equal(1, changes);
    }

    [Fact]
    public void KeysChangeTheSelection()
    {
        Sta.Run(() =>
        {
            var combo = new FlatComboBox();
            combo.SetItems(new[] { "a", "b", "c" }, 0);
            using var form = Sta.Host(combo);
            Sta.Key(combo, Keys.Down); Assert.Equal(1, combo.SelectedIndex);
            Sta.Key(combo, Keys.End); Assert.Equal(2, combo.SelectedIndex);
            Sta.Key(combo, Keys.Up); Assert.Equal(1, combo.SelectedIndex);
            Sta.Key(combo, Keys.Home); Assert.Equal(0, combo.SelectedIndex);
        });
    }

    [Fact]
    public void PaintsTheThemeSurface()
    {
        Sta.Run(() =>
        {
            var combo = new FlatComboBox();
            combo.SetItems(new[] { "a" }, 0);
            using var form = Sta.Host(combo);
            using var bmp = Sta.Render(combo);
            Assert.Equal(OpsisTheme.Current.Surface.ToArgb(), bmp.GetPixel(bmp.Width / 2, bmp.Height - 3).ToArgb());
            Assert.Equal(form.BackColor.ToArgb(), bmp.GetPixel(0, 0).ToArgb());
        });
    }
}

[Collection("ui")]
public class FlatTabsAndButtonTests
{
    [Fact]
    public void ClickingAHeaderSelectsIt()
    {
        Sta.Run(() =>
        {
            var tabs = new FlatTabs { Width = 400 };
            tabs.SetTabs(new[] { "One", "Two", "Three" }, 0);
            using var form = Sta.Host(tabs);
            var seen = -1;
            tabs.SelectedIndexChanged += (_, _) => seen = tabs.SelectedIndex;
            var second = tabs.HeaderBounds()[1];
            Mouse(tabs, second.X + 5);
            Assert.Equal(1, seen);
            Sta.Key(tabs, Keys.Right);
            Assert.Equal(2, tabs.SelectedIndex);
            Sta.Key(tabs, Keys.Right);
            Assert.Equal(2, tabs.SelectedIndex);
            Sta.Key(tabs, Keys.Home);
            Assert.Equal(0, tabs.SelectedIndex);
        });
    }

    private static void Mouse(Control c, int x)
    {
        var method = typeof(Control).GetMethod("OnMouseDown", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)!;
        method.Invoke(c, new object[] { new MouseEventArgs(MouseButtons.Left, 1, x, 5, 0) });
    }

    [Fact]
    public void HeadersRunRightToLeftInRtl()
    {
        var tabs = new FlatTabs { Width = 400, RightToLeft = RightToLeft.Yes };
        tabs.SetTabs(new[] { "One", "Two" }, 0);
        var bounds = tabs.HeaderBounds();
        Assert.True(bounds[0].X > bounds[1].X);
        Assert.Equal(400, bounds[0].Right);
    }

    [Fact]
    public void PrimaryButtonIsFilledWithTheAccent()
    {
        Sta.Run(() =>
        {
            var button = new FlatButton { Text = "OK", Primary = true, AutoSize = false, Size = new Size(120, 34) };
            using var form = Sta.Host(button);
            using var bmp = Sta.Render(button);
            Assert.Equal(OpsisTheme.Current.Accent.ToArgb(), bmp.GetPixel(10, button.Height / 2).ToArgb());
            Assert.Equal(form.BackColor.ToArgb(), bmp.GetPixel(0, 0).ToArgb());
        });
    }
}

[CollectionDefinition("ui", DisableParallelization = true)]
public class UiCollection { }

[Collection("ui")]
public class SliderApiTests
{
    [Fact]
    public void ScrollIsRaisedForTheUserOnly()
    {
        Sta.Run(() =>
        {
            var s = new FlatSlider { Width = 200 };
            s.SetRange(0, 100);
            using var form = Sta.Host(s);
            var scroll = 0; var changed = 0;
            s.Scroll += (_, _) => scroll++;
            s.ValueChanged += (_, _) => changed++;
            s.Value = 30;                       // code
            Sta.Key(s, Keys.Right);             // user
            Sta.Key(s, Keys.End);               // user
            Sta.Key(s, Keys.End);               // user, no change
            Assert.Equal(3, changed);
            Assert.Equal(2, scroll);
        });
    }

    [Fact]
    public void MinimumAndMaximumCanBeSetOneByOne()
    {
        var s = new FlatSlider();
        s.Maximum = 10; s.Minimum = 2;
        Assert.Equal(2, s.Minimum); Assert.Equal(10, s.Maximum);
        s.Value = 99; Assert.Equal(10, s.Value);
        s.Maximum = 5; Assert.Equal(5, s.Value);
    }

    private sealed class Dark : IOpsisTheme
    {
        public bool IsDark => true;
        public Color Background => Color.Black; public Color Surface => Color.Gray; public Color Border => Color.DimGray;
        public Color Text => Color.White; public Color TextMuted => Color.Silver; public Color Accent => Color.Yellow;
        public Color OnAccent => Color.Black;
        public Color SurfaceHover => Color.Magenta;
    }

    [Fact]
    public void ThemeCanOverrideOnAccentAndHover()
    {
        var before = OpsisTheme.Current;
        try
        {
            OpsisTheme.Use(new Dark());
            Assert.Equal(Color.Magenta, FlatDraw.SurfaceHover);
            Assert.Equal(Color.White, ((IOpsisTheme)OpsisPalette.Dark).OnAccent);
        }
        finally { OpsisTheme.Use(before); }
    }
}

[Collection("ui")]
public class FlatToggleTests
{
    private sealed class Probe : FlatToggle { public float Factor = 1f; public override float ScaleFactor => Factor; }

    [Fact]
    public void RowHasTheRequestedWidthAndGrowsWithTheDescription()
    {
        var plain = new FlatToggle { Text = "Show the bars", RowWidth = 480 };
        var described = new FlatToggle { Text = "Show the bars", RowWidth = 480, Description = "Turns every bar on or off without losing its settings." };
        Assert.Equal(480, plain.GetPreferredSize(Size.Empty).Width);
        Assert.True(described.GetPreferredSize(Size.Empty).Height > plain.GetPreferredSize(Size.Empty).Height);
    }

    [Fact]
    public void SwitchIsAtTheRightEdgeAndMirrorsInRtl()
    {
        var ltr = new FlatToggle { Text = "x", Width = 480, Height = 40 };
        var rtl = new FlatToggle { Text = "x", Width = 480, Height = 40, RightToLeft = RightToLeft.Yes };
        Assert.InRange(480 - ltr.SwitchBounds.Right, 4, 8);   // room for the focus ring, which used to be cut off
        Assert.InRange(rtl.SwitchBounds.Left, 4, 8);
    }

    [Fact]
    public void ScalesWithDpi()
    {
        var one = new Probe { Text = "x", Factor = 1f }.GetPreferredSize(Size.Empty);
        var two = new Probe { Text = "x", Factor = 2f }.GetPreferredSize(Size.Empty);
        Assert.Equal(one.Width * 2, two.Width);
        Assert.Equal(80, new Probe { Factor = 2f, Width = 600, Height = 80 }.SwitchBounds.Width);
    }

    [Theory]
    [InlineData(1f, false)]
    [InlineData(1f, true)]
    [InlineData(2f, false)]
    [InlineData(2f, true)]
    public void ConstrainedRowKeepsSwitchClearOfLongLocalizedTextAndBadge(float factor, bool rtl)
    {
        Sta.Run(() =>
        {
            using var toggle = new Probe
            {
                Factor = factor, RowWidth = 520, Text = "Ενημέρωση ρυθμίσεων και πρόσθετες επιλογές",
                Description = "Περιγραφή με αρκετές λέξεις για αναδίπλωση σε περιορισμένο χώρο.",
                Badge = "Επανεκκίνηση απαιτείται — " + new string('W', 100),
                Checked = true, RightToLeft = rtl ? RightToLeft.Yes : RightToLeft.No
            };
            using var form = Sta.Host(toggle);
            int width = (int)(220 * factor);
            var wide = toggle.GetPreferredSize(Size.Empty);
            var narrow = toggle.GetPreferredSize(new Size(width, 0));
            Assert.Equal(width, narrow.Width);
            Assert.True(narrow.Height >= wide.Height);
            toggle.Size = narrow;
            using var image = Sta.Render(toggle);
            var sw = toggle.SwitchBounds;
            Assert.True(sw.Left >= 0 && sw.Right <= width);
            // The on track must remain intact on both sides of the layout.
            int sampleX = rtl ? sw.Right - (int)(5 * factor) : sw.Left + (int)(5 * factor);
            Assert.Equal(OpsisTheme.Current.Accent.ToArgb(), image.GetPixel(sampleX, sw.Top + sw.Height / 2).ToArgb());
        });
    }

    [Fact]
    public void BadgeChangeDoesNotExpandAHostConstrainedRowWidth()
    {
        Sta.Run(() =>
        {
            using var toggle = new FlatToggle { RowWidth = 520, Text = "Settings" };
            using var form = Sta.Host(toggle);
            toggle.Width = 220;
            toggle.Badge = "Long status " + new string('W', 80);
            Assert.Equal(220, toggle.Width);
            using var image = Sta.Render(toggle);
            Assert.Equal(220, image.Width);
        });
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void HighContrastToggleUsesSystemTrackAndThumbColors(bool rtl)
    {
        Sta.Run(() =>
        {
            var previous = OpsisTokens.HighContrastOverride;
            try
            {
                OpsisTokens.HighContrastOverride = true;
                using var toggle = new FlatToggle
                {
                    Text = "Option", Checked = true, RowWidth = 400,
                    RightToLeft = rtl ? RightToLeft.Yes : RightToLeft.No
                };
                using var form = Sta.Host(toggle);
                using var image = Sta.Render(toggle);
                var sw = toggle.SwitchBounds;
                int y = sw.Top + sw.Height / 2;
                int left = sw.Left + sw.Width / 4, right = sw.Right - sw.Width / 4;
                Assert.Equal(SystemColors.Highlight.ToArgb(), image.GetPixel(rtl ? right : left, y).ToArgb());
                Assert.Equal(SystemColors.HighlightText.ToArgb(), image.GetPixel(rtl ? left : right, y).ToArgb());
            }
            finally { OpsisTokens.HighContrastOverride = previous; }
        });
    }

    [Theory]
    [InlineData(1f, 24, 16)]
    [InlineData(2f, 38, 22)]
    [InlineData(2f, 8, 8)]
    public void SwitchBoundsRemainInsideTinyHost(float factor, int width, int height)
    {
        Sta.Run(() =>
        {
            using var toggle = new Probe { Factor = factor, Size = new Size(width, height) };
            foreach (var direction in new[] { RightToLeft.No, RightToLeft.Yes })
            {
                toggle.RightToLeft = direction;
                var bounds = toggle.SwitchBounds;
                Assert.True(bounds.IsEmpty || toggle.ClientRectangle.Contains(bounds));
            }
        });
    }

    [Fact]
    public void DescriptionChangePreservesConstrainedRowWidth()
    {
        Sta.Run(() =>
        {
            using var toggle = new FlatToggle { RowWidth = 520, Text = "Settings" };
            using var form = Sta.Host(toggle);
            toggle.Width = 220;
            toggle.Description = string.Join(" ", Enumerable.Repeat("Long description", 12));
            Assert.Equal(220, toggle.Width);
        });
    }

    [Fact]
    public void OnSwitchShowsTheAccentAndOffDoesNot()
    {
        Sta.Run(() =>
        {
            var on = new FlatToggle { Text = "On", Checked = true, RowWidth = 400 };
            var off = new FlatToggle { Text = "Off", Checked = false, RowWidth = 400, Top = 60 };
            using var form = Sta.Host(on, off);
            using var bmpOn = Sta.Render(on);
            using var bmpOff = Sta.Render(off);
            var p = on.SwitchBounds;
            Assert.Equal(OpsisTheme.Current.Accent.ToArgb(), bmpOn.GetPixel(p.Left + 4, p.Top + p.Height / 2).ToArgb());
            Assert.NotEqual(OpsisTheme.Current.Accent.ToArgb(), bmpOff.GetPixel(p.Left + p.Width / 2, p.Top + p.Height / 2).ToArgb());
        });
    }

    [Fact]
    public void SpaceTogglesAndTheBadgeDoesNotChangeTheValue()
    {
        Sta.Run(() =>
        {
            var t = new FlatToggle { Text = "x", Badge = "Restart needed", RowWidth = 400 };
            using var form = Sta.Host(t);
            t.Focus();
            Sta.Key(t, Keys.Space);
            Application.DoEvents();
            Assert.True(t.Checked);
        });
    }
}

public class ThemeFileTests
{
    [Fact]
    public void EveryNamedThemeHasAPaletteAndIsDistinct()
    {
        var seen = new HashSet<int>();
        foreach (var name in OpsisThemes.Named)
        {
            var p = OpsisThemes.TryGet(name);
            Assert.NotNull(p);
            Assert.True(seen.Add(p!.Accent.ToArgb() ^ p.Background.ToArgb()), name);
            Assert.NotEqual(p.Background.ToArgb(), p.Text.ToArgb());     // text is readable on the background
        }
    }

    [Fact]
    public void LookupIsCaseInsensitiveAndKnowsDarkAndLight()
    {
        Assert.Same(OpsisThemes.Midnight, OpsisThemes.TryGet("MIDNIGHT"));
        Assert.Same(OpsisPalette.Dark, OpsisThemes.TryGet("dark"));
        Assert.Same(OpsisPalette.Light, OpsisThemes.TryGet("Light"));
        Assert.Null(OpsisThemes.TryGet("nonsense"));
        Assert.Null(OpsisThemes.TryGet(null));
    }

    [Fact]
    public void DawnIsLightAndTheOthersAreDark()
    {
        Assert.False(OpsisThemes.Dawn.IsDark);
        Assert.True(OpsisThemes.Midnight.IsDark && OpsisThemes.Forest.IsDark && OpsisThemes.Contrast.IsDark);
    }
}

[Collection("ui")]
public class StableScrollPanelTests
{
    private static (StableScrollPanel Page, Label Live) Make(Form? parent = null)
    {
        var page = new StableScrollPanel { Width = 300, Height = 200 };
        var flow = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, FlowDirection = FlowDirection.TopDown, WrapContents = false };
        for (var i = 0; i < 30; i++) flow.Controls.Add(new Label { Text = "row " + i, AutoSize = false, Height = 24, Width = 250 });
        var live = new Label { Text = "one line", AutoSize = true, MaximumSize = new Size(250, 0) };   // the label of a live status: its text changes
        flow.Controls.Add(live);
        flow.Controls.Add(new TextBox { Width = 200 });
        page.Controls.Add(flow);
        return (page, live);
    }

    [Fact]
    public void ALayoutChangeDoesNotThrowThePageBackToTheTop()
    {
        Sta.Run(() =>
        {
            var (page, live) = Make();
            using var form = Sta.Host(page);
            page.ScrollTo(0, 300);
            Assert.True(page.ScrollOffset.Y >= 250, $"scrolled: {page.ScrollOffset}");
            var before = page.ScrollOffset.Y;
            for (var i = 0; i < 5; i++)
            {
                live.Text = string.Join(" ", Enumerable.Repeat("a longer text of the status that needs another line", i + 1));   // an auto-sized label changes its height
                Application.DoEvents();
                page.PerformLayout();
                Application.DoEvents();
            }
            Assert.Equal(before, page.ScrollOffset.Y);
        });
    }

    [Fact]
    public void TheFocusOfAChildDoesNotScrollThePage()
    {
        Sta.Run(() =>
        {
            var (page, _) = Make();
            using var form = Sta.Host(page);
            page.ScrollTo(0, 0);
            var box = page.Controls[0].Controls.OfType<TextBox>().Single();     // far below the visible part
            box.Focus();
            Application.DoEvents();
            Assert.Equal(0, page.ScrollOffset.Y);
        });
    }

    [Fact]
    public void TheUserCanStillScrollAndTheNewPositionIsKept()
    {
        Sta.Run(() =>
        {
            var (page, live) = Make();
            using var form = Sta.Host(page);
            page.ScrollTo(0, 100);
            page.ScrollTo(0, 400);
            live.Text = "short";
            page.PerformLayout();
            Application.DoEvents();
            Assert.True(page.ScrollOffset.Y >= 350, $"kept: {page.ScrollOffset}");
        });
    }

    [Fact]
    public void ContentThatGetsShorterClampsInsteadOfBreaking()
    {
        Sta.Run(() =>
        {
            var (page, _) = Make();
            using var form = Sta.Host(page);
            page.ScrollTo(0, 400);
            var flow = (FlowLayoutPanel)page.Controls[0];
            for (var i = flow.Controls.Count - 1; i > 3; i--) flow.Controls[i].Visible = false;      // the page is now shorter than the old position
            page.PerformLayout();
            Application.DoEvents();
            Assert.InRange(page.ScrollOffset.Y, 0, Math.Max(0, page.DisplayRectangle.Height));
        });
    }
}

[Collection("ui")]
public class StableScrollRebuildTests
{
    private static (Panel Page, FlowLayoutPanel Flow) Make(bool stable)
    {
        Panel page = stable ? new StableScrollPanel { Width = 300, Height = 200 } : new Panel { Width = 300, Height = 200, AutoScroll = true };
        var flow = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, FlowDirection = FlowDirection.TopDown, WrapContents = false };
        page.Controls.Add(flow);
        Fill(flow);
        return (page, flow);
    }

    private static void Fill(FlowLayoutPanel flow)
    {
        for (var i = 0; i < 30; i++) flow.Controls.Add(new Label { Text = "row " + i, AutoSize = false, Height = 24, Width = 250 });
    }

    /// <summary>A page whose content is rebuilt (a list refreshed, a card replaced). (A plain AutoScroll panel keeps its place in this off-screen test; the jumps of a real window depend on focus and layout timing, so the control keeps the place by itself.)</summary>
    private static int OffsetAfterRebuild(bool stable)
    {
        var offset = 0;
        Sta.Run(() =>
        {
            var (page, flow) = Make(stable);
            using var form = Sta.Host(page);
            page.AutoScrollPosition = new Point(0, 300);
            flow.SuspendLayout();
            flow.Controls.Clear();
            Fill(flow);
            flow.ResumeLayout(true);
            Application.DoEvents();
            page.PerformLayout();
            Application.DoEvents();
            offset = -page.AutoScrollPosition.Y;
        });
        return offset;
    }

    [Fact]
    public void TheStablePanelKeepsItsPositionWhenTheContentIsRebuilt() => Assert.True(OffsetAfterRebuild(stable: true) >= 250);
}

[Collection("ui")]
public class StableScrollPaddingTests
{
    [Fact]
    public void FocusDoesNotMoveAPaddedPageByEvenOnePixel()
    {
        Sta.Run(() =>
        {
            var page = new StableScrollPanel { Width = 300, Height = 200, Padding = new Padding(8, 6, 8, 6) };
            var flow = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, FlowDirection = FlowDirection.TopDown, WrapContents = false };
            for (var i = 0; i < 30; i++) flow.Controls.Add(new Label { Text = "row " + i, AutoSize = false, Height = 24, Width = 250 });
            var box = new TextBox { Width = 200 };
            flow.Controls.Add(box);
            page.Controls.Add(flow);
            using var form = Sta.Host(page);
            page.ScrollTo(0, 300);
            var before = page.ScrollOffset;
            box.Focus();
            Application.DoEvents();
            Assert.Equal(before, page.ScrollOffset);
        });
    }
}
