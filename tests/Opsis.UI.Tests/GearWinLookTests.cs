using Xunit;

namespace Opsis.UI.Tests;

/// <summary>0.5.0 GearWin look: tokens, animation engine, cards, buttons, pills, lists, inputs, dialog. Animation logic is driven by OpsisMotion.Step (no screen, no timer).</summary>
[Collection("ui")]
public class GearWinLookTests
{
    private static void With(bool motion, bool hc, Action body)
    {
        Sta.Run(() =>
        {
            var m = OpsisMotion.EnabledOverride; var h = OpsisTokens.HighContrastOverride; var th = OpsisTheme.Current;
            OpsisMotion.EnabledOverride = motion; OpsisTokens.HighContrastOverride = hc;
            try { body(); }
            finally { OpsisMotion.EnabledOverride = m; OpsisTokens.HighContrastOverride = h; OpsisTheme.Use(th); }
        });
    }

    private sealed class Card : HoverCard { public float S = 1; public override float ScaleFactor => S; }

    // ---------- tokens ----------
    [Fact]
    public void TokensMatchGearWinValues()
    {
        Assert.Equal(8, OpsisTokens.RadiusControl);
        Assert.Equal(2, OpsisTokens.LiftPx);
        Assert.Equal(150, OpsisTokens.DurationHover);
        Assert.InRange(OpsisTokens.DurationHover, 120, 160);
        Assert.Equal(0.32f, OpsisTokens.ShadowOpacity);
        Assert.Equal(48, OpsisTokens.Px(32, 1.5f));
        Assert.Equal(64, OpsisTokens.Px(32, 2f));
    }

    [Fact]
    public void StatusColoursHaveDarkLightAndHighContrastVariants()
    {
        With(true, false, () =>
        {
            var dark = OpsisTokens.Danger(OpsisPalette.Dark); var light = OpsisTokens.Danger(OpsisPalette.Light);
            Assert.NotEqual(dark, light);
            OpsisTokens.HighContrastOverride = true;
            var hc = OpsisTokens.Danger(OpsisPalette.Dark);
            Assert.NotEqual(dark, hc);
            Assert.NotEqual(OpsisTokens.Warning(OpsisPalette.Dark), OpsisTokens.Success(OpsisPalette.Dark));
        });
    }

    [Fact]
    public void ThemeContrastOfStatusColoursAgainstSurfaceIsReadable()
    {
        foreach (var p in new[] { OpsisPalette.Dark, OpsisPalette.Light })
            foreach (var c in new[] { OpsisTokens.Danger(p), OpsisTokens.Warning(p), OpsisTokens.Success(p) })
                Assert.True(Ratio(c, p.Surface) >= 3.0, $"{c} on {p.Surface}");
    }

    private static double Lum(Color c)
    {
        double F(int v) { var x = v / 255.0; return x <= 0.03928 ? x / 12.92 : Math.Pow((x + 0.055) / 1.055, 2.4); }
        return 0.2126 * F(c.R) + 0.7152 * F(c.G) + 0.0722 * F(c.B);
    }
    private static double Ratio(Color a, Color b) { var l1 = Lum(a); var l2 = Lum(b); return (Math.Max(l1, l2) + 0.05) / (Math.Min(l1, l2) + 0.05); }

    // ---------- animation engine ----------
    [Fact]
    public void TweenReachesTargetAndStopsRunning()
    {
        With(true, false, () =>
        {
            var t = new Tween(); var frames = 0; t.Changed = () => frames++;
            t.To(1f, 150);
            Assert.True(t.Running); Assert.Equal(1, OpsisMotion.ActiveCount);
            OpsisMotion.Step(75);
            Assert.InRange(t.Value, 0.5f, 0.99f);  // ease-out: past half way at half time
            OpsisMotion.Step(75);
            Assert.Equal(1f, t.Value); Assert.False(t.Running); Assert.Equal(0, OpsisMotion.ActiveCount);
            Assert.True(frames >= 2);
        });
    }

    [Fact]
    public void TweenReversesSmoothlyFromTheCurrentValue()
    {
        With(true, false, () =>
        {
            var t = new Tween();
            t.To(1f, 150); OpsisMotion.Step(50);
            var mid = t.Value;
            t.To(0f, 150);
            Assert.Equal(mid, t.Value);          // no jump
            OpsisMotion.Step(20);
            Assert.True(t.Value < mid);
            OpsisMotion.Step(200);
            Assert.Equal(0f, t.Value);
        });
    }

    [Fact]
    public void TweenSnapsWhenMotionIsOff()
    {
        With(false, false, () =>
        {
            var t = new Tween(); t.To(1f, 150);
            Assert.Equal(1f, t.Value); Assert.False(t.Running); Assert.Equal(0, OpsisMotion.ActiveCount);
        });
        With(true, true, () => { OpsisMotion.EnabledOverride = null; Assert.False(OpsisMotion.Enabled); var t = new Tween(); t.To(1f, 150); Assert.Equal(1f, t.Value); }); // High Contrast also disables motion
    }

    [Fact]
    public void LoopPingPongsAndStaysStillWithoutMotion()
    {
        With(true, false, () =>
        {
            var t = new Tween(); t.Loop(800, true, 0f);
            OpsisMotion.Step(800); var a = t.Value;
            OpsisMotion.Step(400);
            Assert.True(t.Running); Assert.InRange(t.Value, 0f, 1f); Assert.NotEqual(a, t.Value);
            t.Stop(); Assert.Equal(0, OpsisMotion.ActiveCount);
        });
        With(false, false, () => { var t = new Tween(); t.Loop(800, true, 0.2f); Assert.False(t.Running); Assert.Equal(0.2f, t.Value); });
    }

    [Fact]
    public void AnimationFramesAllocateNothing()
    {
        With(true, false, () =>
        {
            var tweens = Enumerable.Range(0, 20).Select(_ => new Tween { Changed = () => { } }).ToArray();
            foreach (var t in tweens) t.To(1f, 100000);
            OpsisMotion.Step(16); // warm up
            var before = GC.GetAllocatedBytesForCurrentThread();
            for (var i = 0; i < 500; i++) OpsisMotion.Step(16);
            var delta = GC.GetAllocatedBytesForCurrentThread() - before;
            foreach (var t in tweens) t.Stop();
            Assert.True(delta == 0, $"allocated {delta} bytes in 500 frames");
        });
    }

    // ---------- HoverCard ----------
    [Theory]
    [InlineData(1f)]
    [InlineData(1.5f)]
    [InlineData(2f)]
    public void CardLiftsTwoPixelsAtScaleAndMovesItsChildren(float s)
    {
        With(true, false, () =>
        {
            var card = new Card { S = s, Size = new Size(300, 160) };
            var child = new Label { Text = "x", Location = new Point(40, 40), AutoSize = true };
            card.Controls.Add(child);
            using var form = Sta.Host(card);
            var rest = child.Top;
            card.SetHot(true);
            OpsisMotion.Step(40);
            Assert.True(card.LiftAmount > 0 && card.LiftAmount < 1);
            OpsisMotion.Step(200);
            Assert.Equal(1f, card.LiftAmount);
            Assert.Equal(-(int)Math.Round(2 * s), card.LiftOffset);
            Assert.Equal(rest + card.LiftOffset, child.Top);
            card.SetHot(false);
            OpsisMotion.Step(300);
            Assert.Equal(0f, card.LiftAmount);
            Assert.Equal(rest, child.Top);
        });
    }

    [Fact]
    public void CardShadowGrowsWithLiftAndIsOffInHighContrast()
    {
        Assert.Equal(0, HoverCard.ShadowAlpha(0f, false));
        Assert.Equal(82, HoverCard.ShadowAlpha(1f, false));   // 0.32 x 255
        Assert.InRange(HoverCard.ShadowAlpha(0.5f, false), 40, 42);
        Assert.Equal(0, HoverCard.ShadowAlpha(1f, true));
    }

    [Fact]
    public void CardDoesNotMoveWithReduceMotionOrHighContrast()
    {
        With(false, false, () =>
        {
            var card = new Card { Size = new Size(200, 100) };
            var child = new Label { Location = new Point(30, 30) }; card.Controls.Add(child);
            using var form = Sta.Host(card);
            var rest = child.Top;
            card.SetHot(true);
            Assert.Equal(1f, card.LiftAmount);   // instant state change...
            Assert.True(card.IsHot);
        });
        With(true, true, () =>
        {
            var card = new Card { Size = new Size(200, 100) };
            var child = new Label { Location = new Point(30, 30) }; card.Controls.Add(child);
            using var form = Sta.Host(card);
            var rest = child.Top;
            card.SetHot(true); OpsisMotion.Step(300);
            Assert.Equal(rest, child.Top);       // ...but a High Contrast card never moves
            using var bmp = Sta.Render(card);
            Assert.NotNull(bmp);
        });
    }

    [Fact]
    public void CardKeepsRoomForShadowAndHonoursDpiAndKeyboard()
    {
        With(true, false, () =>
        {
            var card = new Card { S = 1.5f, Size = new Size(300, 160), Clickable = true };
            using var form = Sta.Host(card);
            Assert.Equal(15, card.ShadowInset);
            Assert.True(card.Padding.Left >= card.ShadowInset + 24 - 1);
            Assert.True(card.TabStop); Assert.True(card.Clickable);
            var clicks = 0; card.Click += (_, _) => clicks++;
            Sta.Key(card, Keys.Enter);
            Assert.Equal(1, clicks);
            Assert.True(card.BodyBounds.Width < card.Width);
        });
    }

    // ---------- buttons ----------
    private sealed class Btn : FlatButton { public float S = 1; public override float ScaleFactor => S; }

    [Fact]
    public void ButtonKindsAreBackwardsCompatibleAndFadeOnHover()
    {
        With(true, false, () =>
        {
            var b = new Btn { Text = "Delete", Kind = ButtonKind.Danger };
            Assert.False(b.Primary);
            b.Primary = true; Assert.Equal(ButtonKind.Primary, b.Kind);
            b.SetPrimary(false); Assert.Equal(ButtonKind.Secondary, b.Kind);
            using var form = Sta.Host(b);
            b.Kind = ButtonKind.Danger;
            Assert.Equal(0f, b.HoverAmount);
            b.GetType().GetMethod("OnMouseEnter", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)!.Invoke(b, new object[] { EventArgs.Empty });
            OpsisMotion.Step(60); Assert.InRange(b.HoverAmount, 0.1f, 0.99f);
            OpsisMotion.Step(100); Assert.Equal(1f, b.HoverAmount);
            using var bmp = Sta.Render(b);
            var c = bmp.GetPixel(bmp.Width / 2, 3);
            Assert.True(c.R > c.G + 40, "danger fill is red-ish");
        });
    }

    [Fact]
    public void ButtonStopsFeedbackWhenDisabledOrHidden()
    {
        With(true, false, () =>
        {
            using var b = new Btn { Text = "Apply" };
            using var form = Sta.Host(b);
            var enter = typeof(FlatButton).GetMethod("OnMouseEnter", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)!;
            enter.Invoke(b, new object[] { EventArgs.Empty });
            b.Enabled = false;
            Assert.Equal(0f, b.HoverAmount);
            Assert.Equal(0, OpsisMotion.ActiveCount);
            b.Enabled = true;
            enter.Invoke(b, new object[] { EventArgs.Empty });
            b.Visible = false;
            Assert.Equal(0f, b.HoverAmount);
            Assert.Equal(0, OpsisMotion.ActiveCount);
        });
    }

    [Fact]
    public void HighContrastButtonsAndComboUseSystemSurfaces()
    {
        With(false, true, () =>
        {
            using var button = new Btn { Text = "Apply", Kind = ButtonKind.Primary, AutoSize = false, Size = new Size(140, 36) };
            using var combo = new FlatComboBox { Size = new Size(140, 36), Top = 45 };
            combo.SetItems(new[] { "One", "Two" });
            using var form = Sta.Host(button, combo);
            using var b = Sta.Render(button);
            using var d = Sta.Render(combo);
            Assert.Equal(SystemColors.Highlight.ToArgb(), b.GetPixel(b.Width / 2, 4).ToArgb());
            Assert.Equal(SystemColors.Window.ToArgb(), d.GetPixel(d.Width / 2, 4).ToArgb());
        });
    }

    [Fact]
    public void RunningAnimationsSettleWhenMotionPolicyChanges()
    {
        With(true, false, () =>
        {
            var finite = new Tween();
            var loop = new Tween();
            finite.To(1f, 150);
            loop.Loop(800, true, .2f);
            OpsisMotion.Step(40);
            OpsisMotion.EnabledOverride = false;
            OpsisMotion.Step(16);
            Assert.Equal(1f, finite.Value);
            Assert.Equal(.2f, loop.Value);
            Assert.False(finite.Running);
            Assert.False(loop.Running);
            Assert.Equal(0, OpsisMotion.ActiveCount);
        });
    }

    [Fact]
    public void SharedForegroundRemainsReadableAcrossPalettesAndHover()
    {
        With(false, false, () =>
        {
            foreach (var name in OpsisThemes.Named.Concat(new[] { "dark", "light" }))
            {
                IOpsisTheme theme = OpsisThemes.TryGet(name)!;
                foreach (var fill in new[] { theme.Accent, FlatDraw.Blend(theme.Accent, Color.White, .15), theme.Surface, theme.SurfaceHover })
                {
                    Assert.True(Contrast.Ratio(FlatDraw.ReadableForeground(theme.OnAccent, fill), fill) >= 4.5);
                    Assert.True(Contrast.Ratio(FlatDraw.ReadableForeground(theme.Accent, fill, 3), fill) >= 3);
                }
            }
        });
    }

    // ---------- badge, dot, progress ----------
    [Fact]
    public void BadgeSizesToTextAndScales()
    {
        With(true, false, () =>
        {
            var b = new Badge { Text = "Restart needed", Kind = BadgeKind.Warning };
            using var form = Sta.Host(b);
            var w100 = b.Width;
            Assert.True(w100 > 60 && b.Height >= 20);
            Assert.NotEqual(b.KindColor(OpsisPalette.Dark), new Badge { Kind = BadgeKind.Success }.KindColor(OpsisPalette.Dark));
            b.Active = true; using var bmp = Sta.Render(b); Assert.True(bmp.Width == w100);
        });
    }

    [Fact]
    public void PulsingDotAnimatesOrStaysStill()
    {
        With(true, false, () =>
        {
            var d = new PulsingDot(); d.SetPulsing(true);
            Assert.True(d.Pulsing); OpsisMotion.Step(400);
            Assert.InRange(PulsingDot.OpacityOf(d.Phase), 0.25f, 1f);
            Assert.Equal(1.35f, PulsingDot.ScaleOf(1f), 3); Assert.Equal(0.25f, PulsingDot.OpacityOf(1f), 3);
            d.SetPulsing(false); Assert.False(d.Pulsing);
        });
        With(false, false, () => { var d = new PulsingDot(); d.SetPulsing(true); Assert.False(d.Pulsing); Assert.Equal(1f, PulsingDot.OpacityOf(d.Phase)); });
    }

    [Fact]
    public void ProgressFillsProportionallyAndMarqueeStaysInsideTheTrack()
    {
        With(true, false, () =>
        {
            var p = new FlatProgress { Width = 300 }; p.Value = 50;
            Assert.Equal(150, p.FillBounds().Width);
            p.Indeterminate = true;
            for (var i = 0; i < 100; i++) { OpsisMotion.Step(30); var f = p.FillBounds(); Assert.True(f.X >= 0 && f.Right <= 300); }
            p.Indeterminate = false; Assert.Equal(0, OpsisMotion.ActiveCount);
        });
        With(false, false, () => { var p = new FlatProgress { Width = 300, Indeterminate = true }; Assert.Equal(100, p.FillBounds().Width); });
    }

    // ---------- pills ----------
    private sealed class Nav : PillNav { public float S = 1; public override float ScaleFactor => S; }

    [Fact]
    public void PillNavSelectsWithKeysAndMirrorsInRtl()
    {
        With(true, false, () =>
        {
            var n = new Nav { Width = 400 };
            n.SetItems(new[] { "General", "Bars", "Look" }, 0);
            using var form = Sta.Host(n);
            var changes = 0; n.SelectedIndexChanged += (_, _) => changes++;
            Assert.True(n.ItemBounds(0).X < n.ItemBounds(1).X);
            Sta.Key(n, Keys.Right); Assert.Equal(1, n.SelectedIndex);
            Sta.Key(n, Keys.End); Assert.Equal(2, n.SelectedIndex);
            Sta.Key(n, Keys.Home); Assert.Equal(0, n.SelectedIndex);
            Assert.Equal(3, changes);
            n.RightToLeft = RightToLeft.Yes;
            Assert.True(n.ItemBounds(0).X > n.ItemBounds(1).X);
            Sta.Key(n, Keys.Left); Assert.Equal(1, n.SelectedIndex);   // in RTL, Left = next
        });
    }

    [Fact]
    public void PillNavRailStacksVerticallyAndChipPaddingIsSmaller()
    {
        With(true, false, () =>
        {
            var n = new Nav { Style = PillStyle.Rail, Size = new Size(180, 300) };
            n.SetItems(new[] { "Home", "System", "Network" }, 1);
            Assert.True(n.ItemBounds(1).Y > n.ItemBounds(0).Y);
            Assert.True(PillNav.ItemPadding(PillStyle.Chip).Width < PillNav.ItemPadding(PillStyle.Tab).Width);
            using var form = Sta.Host(n); using var bmp = Sta.Render(n); Assert.True(bmp.Height == 300);
            var s2 = new Nav { S = 2f, Style = PillStyle.Tab, Width = 800 }; s2.SetItems(new[] { "A" }, 0);
            var s1 = new Nav { S = 1f, Style = PillStyle.Tab, Width = 800 }; s1.SetItems(new[] { "A" }, 0);
            Assert.True(s2.ItemBounds(0).Height > s1.ItemBounds(0).Height);
        });
    }

    // ---------- scrollbar / list ----------
    [Fact]
    public void ScrollThumbMathIsConsistent()
    {
        var (off0, len) = FlatScrollBar.ThumbSpan(200, 0, 100, 25, 0, 24);
        Assert.Equal(0, off0); Assert.Equal(50, len);
        var (offEnd, _) = FlatScrollBar.ThumbSpan(200, 0, 100, 25, 75, 24);
        Assert.Equal(150, offEnd);
        Assert.Equal(75, FlatScrollBar.ValueAt(200, 0, 100, 25, 150, 24));
        var (_, small) = FlatScrollBar.ThumbSpan(200, 0, 10000, 10, 0, 24);
        Assert.Equal(24, small);   // never thinner than the minimum
    }

    [Fact]
    public void ListSelectsScrollsAndKeepsSelectionVisible()
    {
        With(true, false, () =>
        {
            var l = new FlatList { Size = new Size(240, 128) };
            l.SetItems(Enumerable.Range(0, 30).Select(i => "Item " + i), 0);
            using var form = Sta.Host(l);
            Assert.True(l.NeedsScroll); Assert.Equal(4, l.VisibleRows);
            Sta.Key(l, Keys.End); Assert.Equal(29, l.SelectedIndex); Assert.True(l.TopIndex >= 26);
            Sta.Key(l, Keys.Home); Assert.Equal(0, l.SelectedIndex); Assert.Equal(0, l.TopIndex);
            Sta.Key(l, Keys.PageDown); Assert.Equal(4, l.SelectedIndex);
            using var bmp = Sta.Render(l); Assert.NotNull(bmp);
            var short1 = new FlatList { Size = new Size(240, 400) }; short1.SetItems(new[] { "a", "b" }, 1);
            Assert.False(short1.NeedsScroll);
        });
    }

    // ---------- input, tooltip, glyphs ----------
    [Fact]
    public void TextBoxRoundTripsTextFocusAndReadOnly()
    {
        With(true, false, () =>
        {
            var tb = new FlatTextBox { Text = "abc", PlaceholderText = "type" };
            using var form = Sta.Host(tb);
            Assert.Equal("abc", tb.Text); Assert.Equal("abc", tb.InnerTextBox.Text);
            var changed = 0; tb.TextChanged += (_, _) => changed++;
            tb.Text = "abcd"; Assert.Equal(1, changed);
            tb.ReadOnly = true; Assert.True(tb.InnerTextBox.ReadOnly);
            Assert.True(tb.InnerTextBox.Height <= tb.Height);
            using var bmp = Sta.Render(tb); Assert.NotNull(bmp);
        });
    }

    [Fact]
    public void ToolTipIsOwnerDrawnAndThemeFollowing()
    {
        With(true, false, () => { var tip = new FlatToolTip(); Assert.True(tip.OwnerDraw); tip.Dispose(); });
    }

    [Theory]
    [InlineData(GlyphKind.Monitor)] [InlineData(GlyphKind.Disk)] [InlineData(GlyphKind.SignalBars)] [InlineData(GlyphKind.Battery)]
    [InlineData(GlyphKind.Shield)] [InlineData(GlyphKind.Gear)] [InlineData(GlyphKind.Info)] [InlineData(GlyphKind.Warning)]
    [InlineData(GlyphKind.Error)] [InlineData(GlyphKind.Question)] [InlineData(GlyphKind.Check)]
    public void EveryGlyphDrawsSomething(GlyphKind kind)
    {
        using var bmp = new Bitmap(40, 40);
        using (var g = Graphics.FromImage(bmp)) { g.Clear(Color.Black); Glyphs.Draw(g, kind, new Rectangle(0, 0, 40, 40), Color.White); }
        var lit = 0;
        for (var y = 0; y < 40; y++) for (var x = 0; x < 40; x++) if (bmp.GetPixel(x, y).R > 100) lit++;
        Assert.InRange(lit, 20, 1200);
    }

    // ---------- dialog ----------
    [Fact]
    public void MessageBoxHasThemedButtonsAndKeysForEveryCombination()
    {
        With(true, false, () =>
        {
            foreach (var (kind, count, accept) in new[] { (MessageBoxButtons.OK, 1, DialogResult.OK), (MessageBoxButtons.OKCancel, 2, DialogResult.OK), (MessageBoxButtons.YesNo, 2, DialogResult.Yes), (MessageBoxButtons.YesNoCancel, 3, DialogResult.Yes) })
            {
                using var f = ThemedMessageBox.Create("Delete this?", "Opsis", kind, MessageBoxIcon.Warning);
                f.CreateControl(); f.DoLayout();
                Assert.Equal(count, f.Buttons.Count);
                Assert.Equal(accept, ((Button)f.AcceptButton!).DialogResult);
                Assert.Equal(ButtonKind.Primary, f.Buttons[^1].Kind);
                Assert.NotNull(f.CancelButton);
                Assert.NotNull(f.Glyph);
                Assert.Equal(OpsisTheme.Current.Background, f.BackColor);
            }
            using var d = ThemedMessageBox.Create("Really?", "x", MessageBoxButtons.YesNo, MessageBoxIcon.Question, destructive: true);
            Assert.Equal(ButtonKind.Danger, d.Buttons[^1].Kind);
            Assert.Equal(OpsisStrings.T("ui.yes"), d.Buttons[^1].Text);
        });
    }

    [Theory]
    [InlineData(1f, false)] [InlineData(1.5f, false)] [InlineData(2f, true)]
    public void MessageBoxLayoutFitsAtScaleAndMirrorsInRtl(float s, bool rtl)
    {
        With(true, false, () =>
        {
            using var f = ThemedMessageBox.Create(new string('w', 30) + " " + string.Join(" ", Enumerable.Repeat("long message text", 12)), "t", MessageBoxButtons.YesNo, MessageBoxIcon.Error);
            if (rtl) f.RightToLeft = RightToLeft.Yes;
            f.CreateControl(); f.UseScale(s);
            foreach (Control c in f.Controls) Assert.True(c.Left >= 0 && c.Right <= f.ClientSize.Width && c.Bottom <= f.ClientSize.Height, $"{c.GetType().Name} outside");
            Assert.True(f.ClientSize.Width >= (int)(440 * s) - 1);
            var primary = f.Buttons[^1];
            if (rtl) Assert.True(primary.Left < f.ClientSize.Width / 2); else Assert.True(primary.Left > f.ClientSize.Width / 2);
            Assert.True(f.Glyph!.Left > f.ClientSize.Width / 2 == rtl);
        });
    }
}
