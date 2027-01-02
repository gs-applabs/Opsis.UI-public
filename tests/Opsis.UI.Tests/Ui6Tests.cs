using Xunit;

namespace Opsis.UI.Tests;

public sealed class Ui6SettingsSessionTests
{
    private sealed class Model
    {
        public int Volume { get; set; }
        public List<string> Topics { get; set; } = new();
        public Model Copy() => new() { Volume = Volume, Topics = new List<string>(Topics) };
    }

    private static SettingsEditSession<Model> Session(int volume = 25, int limit = 20) =>
        new(new Model { Volume = volume }, m => m.Copy(),
            (a, b) => a.Volume == b.Volume && a.Topics.SequenceEqual(b.Topics), limit);

    [Fact]
    public void CopiesPreventExternalMutation()
    {
        var session = Session();
        session.Working.Volume = 99;
        session.Working.Topics.Add("outside");
        session.Baseline.Topics.Add("outside");
        Assert.Equal(25, session.Working.Volume);
        Assert.Empty(session.Working.Topics);
        Assert.False(session.HasChanges);
    }

    [Fact]
    public void UndoRedoAndNewEditBranch()
    {
        var session = Session();
        Assert.True(session.Update(m => m.Volume = 30));
        Assert.True(session.Update(m => m.Volume = 40));
        Assert.True(session.Undo());
        Assert.Equal(30, session.Working.Volume);
        Assert.True(session.Redo());
        Assert.Equal(40, session.Working.Volume);
        Assert.True(session.Undo());
        session.Update(m => m.Volume = 50);
        Assert.False(session.CanRedo);
        Assert.True(session.HasChanges);
    }

    [Fact]
    public void NoopDoesNotCreateUndoPoint()
    {
        var session = Session();
        Assert.False(session.Update(m => m.Volume = 25));
        Assert.False(session.CanUndo);
    }

    [Fact]
    public void HistoryIsBounded()
    {
        var session = Session(limit: 2);
        for (var i = 0; i < 40; i++) session.Update(m => m.Volume++);
        Assert.Equal(2, session.UndoCount);
        Assert.True(session.Undo());
        Assert.True(session.Undo());
        Assert.False(session.Undo());
    }

    [Fact]
    public void ApplyCommitsOnlyWhenPersistenceSucceeds()
    {
        var session = Session();
        session.Update(m => m.Volume = 80);
        Assert.Throws<InvalidOperationException>(() => session.Apply(_ => throw new InvalidOperationException("disk full")));
        Assert.True(session.HasChanges);
        Assert.True(session.CanUndo);
        Model? saved = null;
        session.Apply(m => { saved = m.Copy(); m.Volume = 1; });
        Assert.Equal(80, saved!.Volume);
        Assert.Equal(80, session.Baseline.Volume);
        Assert.False(session.HasChanges);
        Assert.False(session.CanUndo);
    }

    [Fact]
    public void ReentrantEditCannotOverwriteAnInProgressDraft()
    {
        var session = Session();
        Assert.Throws<InvalidOperationException>(() => session.Update(m =>
        {
            m.Volume = 90;
            session.Update(n => n.Volume = 70);
        }));
        Assert.Equal(25, session.Working.Volume);
        Assert.False(session.CanUndo);
        Assert.True(session.Update(m => m.Volume = 40));
    }

    [Fact]
    public void ReentrantPersistenceCannotClearPendingEdits()
    {
        var session = Session();
        session.Update(m => m.Volume = 80);
        Assert.Throws<InvalidOperationException>(() => session.Apply(_ => session.Cancel()));
        Assert.Equal(80, session.Working.Volume);
        Assert.Equal(25, session.Baseline.Volume);
        Assert.True(session.CanUndo);
        session.Apply(_ => { });
        Assert.False(session.HasChanges);
    }

    [Fact]
    public void FailedCloneCannotDiscardOldestUndoPoint()
    {
        int copiesBeforeFailure = int.MaxValue;
        var session = new SettingsEditSession<Model>(new Model { Volume = 25 }, m =>
        {
            if (--copiesBeforeFailure == 0) throw new InvalidOperationException("clone failed");
            return m.Copy();
        }, (a,b) => a.Volume == b.Volume, 1);
        session.Update(m => m.Volume = 40);
        copiesBeforeFailure = 2; // proposed copy succeeds; history snapshot fails
        Assert.Throws<InvalidOperationException>(() => session.Replace(new Model { Volume = 90 }));
        copiesBeforeFailure = int.MaxValue;
        Assert.Equal(40, session.Working.Volume);
        Assert.Equal(1, session.UndoCount);
        Assert.True(session.Undo());
        Assert.Equal(25, session.Working.Volume);
    }

    [Fact]
    public void FailedPreparationDoesNotInvokePersistence()
    {
        int copiesBeforeFailure = int.MaxValue;
        var session = new SettingsEditSession<Model>(new Model { Volume = 25 }, m =>
        {
            if (--copiesBeforeFailure == 0) throw new InvalidOperationException("clone failed");
            return m.Copy();
        }, (a,b) => a.Volume == b.Volume);
        session.Update(m => m.Volume = 40);
        copiesBeforeFailure = 3;
        bool written = false;
        Assert.Throws<InvalidOperationException>(() => session.Apply(_ => written = true));
        Assert.False(written);
        copiesBeforeFailure = int.MaxValue;
        Assert.Equal(25, session.Baseline.Volume);
        Assert.Equal(40, session.Working.Volume);
        Assert.True(session.CanUndo);
    }

    [Fact]
    public void CancelRestoresBaselineAndClearsHistory()
    {
        var session = Session();
        session.Update(m => m.Topics.Add("news"));
        Assert.True(session.HasChanges);
        session.Cancel();
        Assert.False(session.HasChanges);
        Assert.False(session.CanUndo);
        Assert.Empty(session.Working.Topics);
    }
}

[Collection("ui")]
public sealed class Ui6VisualControlsTests
{
    [Fact]
    public void SparklineIgnoresInvalidNumbersAndNeverReturnsNonfinitePoints()
    {
        var points = MetricSparkline.BuildPoints(
            new[] { double.NaN, double.NegativeInfinity, -double.MaxValue, 0, double.MaxValue, double.PositiveInfinity },
            new RectangleF(0, 0, 90, 40));
        Assert.Equal(3, points.Length);
        Assert.All(points, p =>
        {
            Assert.True(float.IsFinite(p.X) && float.IsFinite(p.Y));
            Assert.InRange(p.X, 0, 90);
            Assert.InRange(p.Y, 0, 40);
        });
    }

    [Fact]
    public void SparklinePreservesExtremeFiniteAndSubnormalTrends()
    {
        var bounds = new RectangleF(10, 20, 90, 40);
        var extreme = MetricSparkline.BuildPoints(new[] { -double.MaxValue, 0d, double.MaxValue }, bounds);
        Assert.Equal(new PointF(10, 60), extreme[0]);
        Assert.Equal(new PointF(55, 40), extreme[1]);
        Assert.Equal(new PointF(100, 20), extreme[2]);
        var tiny = MetricSparkline.BuildPoints(new[] { 0d, double.Epsilon, 2 * double.Epsilon }, bounds);
        Assert.Equal(extreme, tiny);
        var descending = MetricSparkline.BuildPoints(new[] { double.MaxValue, -double.MaxValue }, bounds);
        Assert.Equal(20f, descending[0].Y);
        Assert.Equal(60f, descending[1].Y);
    }

    [Fact]
    public void SparklineRejectsNonfiniteOrOverflowingBounds()
    {
        foreach (var bounds in new[] {
            new RectangleF(float.NaN, 0, 100, 20),
            new RectangleF(0, float.PositiveInfinity, 100, 20),
            new RectangleF(0, 0, float.PositiveInfinity, 20),
            new RectangleF(float.MaxValue, 0, float.MaxValue, 20),
            new RectangleF(0, float.MaxValue, 100, float.MaxValue) })
            Assert.Empty(MetricSparkline.BuildPoints(new[] { 1d, 2d }, bounds));
        var points = MetricSparkline.BuildPoints(new[] { 1d, 2d, 3d }, new RectangleF(0, 0, float.MaxValue, 20));
        Assert.All(points, p => Assert.True(float.IsFinite(p.X) && float.IsFinite(p.Y)));
    }

    [Fact]
    public void MetricCardHighContrastUsesSystemBackground()
    {
        Sta.Run(() =>
        {
            var previous = OpsisTokens.HighContrastOverride;
            try
            {
                OpsisTokens.HighContrastOverride = true;
                using var card = new OpsisMetricCard { Heading = "CPU", ValueText = "42%" };
                card.SetSamples(new[] { 10d, 20d, 30d });
                using var form = Sta.Host(card);
                using var bitmap = Sta.Render(card);
                Assert.Equal(SystemColors.Window.ToArgb(), bitmap.GetPixel(bitmap.Width - 1, bitmap.Height - 1).ToArgb());
            }
            finally { OpsisTokens.HighContrastOverride = previous; }
        });
    }

    [Fact]
    public void SparklineUsesOnlyRecentBoundedSamplesAndFlatSeriesIsCentered()
    {
        var points = MetricSparkline.BuildPoints(Enumerable.Repeat(9.0, 1000).ToArray(), new RectangleF(10, 20, 120, 40));
        Assert.Equal(MetricSparkline.MaximumSamples, points.Length);
        Assert.All(points, p => Assert.Equal(40f, p.Y));
    }

    [Fact]
    public void SparklineHandlesEmptyInvalidDimensionsAndSingleValue()
    {
        Assert.Empty(MetricSparkline.BuildPoints(Array.Empty<double>(), new RectangleF(0, 0, 100, 30)));
        Assert.Empty(MetricSparkline.BuildPoints(new[] { 10d }, RectangleF.Empty));
        var one = MetricSparkline.BuildPoints(new[] { 10d }, new RectangleF(0, 0, 100, 30));
        Assert.Single(one);
        Assert.Equal(50f, one[0].X);
    }

    [Fact]
    public void MetricCardKeepsBoundedTelemetryAndAccessibleText()
    {
        Sta.Run(() =>
        {
            using var card = new OpsisMetricCard { Heading = "CPU", ValueText = "42%", Detail = "Last 5 min" };
            card.SetSamples(Enumerable.Range(0, 300).Select(i => (double)i));
            Assert.Equal(120, card.SampleCount);
            Assert.Equal("CPU", card.AccessibleName);
            Assert.Contains("42%", card.AccessibleDescription);
            using var form = Sta.Host(card);
            using var image = Sta.Render(card);
            Assert.True(image.Width > 0);
        });
    }

    [Fact]
    public void NoticeBannerInvokesActionsAndCanBeDismissed()
    {
        Sta.Run(() =>
        {
            using var notice = new OpsisNoticeBanner
            {
                Heading = "Breaking", Message = "A new event", ActionText = "Open", Severity = StatusSeverity.Warning
            };
            using var form = Sta.Host(notice);
            var dismissed = 0;
            notice.Dismissed += (_, _) => dismissed++;
            Assert.Equal("Breaking", notice.AccessibleName);
            notice.Dismiss();
            Assert.Equal(1, dismissed);
            Assert.False(notice.Visible);
        });
    }

    [Fact]
    public void TimelineCardIsAccessibleAndRenders()
    {
        Sta.Run(() =>
        {
            using var card = new OpsisTimelineCard
            {
                TimeLabel = "1821", Heading = "Historical event", DescriptionText = "Details", Highlighted = true
            };
            using var form = Sta.Host(card);
            using var image = Sta.Render(card);
            Assert.True(image.Width > 0);
            Assert.Equal("Historical event", card.AccessibleName);
            Assert.Contains("1821", card.AccessibleDescription);
        });
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void NarrowNoticeRetainsActionAndDismissWithoutOverlap(bool rtl)
    {
        Sta.Run(() =>
        {
            using var notice = new OpsisNoticeBanner
            {
                Size = new Size(180, 120), Heading = "Important", Message = "Details",
                ActionText = "Open information", RightToLeft = rtl ? RightToLeft.Yes : RightToLeft.No
            };
            using var form = Sta.Host(notice);
            var buttons = notice.Controls.OfType<FlatButton>().ToArray();
            Assert.Equal(2, buttons.Length);
            Assert.All(buttons, b => { Assert.True(b.Visible); Assert.True(notice.ClientRectangle.Contains(b.Bounds)); });
            Assert.False(buttons[0].Bounds.IntersectsWith(buttons[1].Bounds));
            foreach (var label in notice.Controls.OfType<Label>())
                Assert.All(buttons, b => Assert.False(label.Bounds.IntersectsWith(b.Bounds)));
            int invoked = 0;
            notice.ActionRequested += (_, _) => invoked++;
            buttons.Single(b => b.Text == notice.ActionText).PerformClick();
            Assert.Equal(1, invoked);
            notice.Size = new Size(460, 94);
            Assert.All(buttons, b => Assert.True(b.Visible));
        });
    }

    [Fact]
    public void NoticeHighContrastUsesSystemColors()
    {
        Sta.Run(() =>
        {
            var previous = OpsisTokens.HighContrastOverride;
            try
            {
                OpsisTokens.HighContrastOverride = true;
                using var notice = new OpsisNoticeBanner { Heading = "Alert", Message = "Details" };
                using var form = Sta.Host(notice);
                Assert.Equal(SystemColors.Window, notice.BackColor);
                Assert.All(notice.Controls.OfType<Label>(), l =>
                {
                    Assert.Equal(SystemColors.Window, l.BackColor);
                    Assert.Equal(SystemColors.WindowText, l.ForeColor);
                });
            }
            finally { OpsisTokens.HighContrastOverride = previous; }
        });
    }

    [Fact]
    public void MediaTileAccessibleActionHonorsAvailabilityAndSelection()
    {
        Sta.Run(() =>
        {
            using var tile = new OpsisMediaTile { Text = "Book", Subtitle = "Author", Selected = true };
            using var form = Sta.Host(tile);
            int clicks = 0;
            tile.Click += (_, _) => clicks++;
            Assert.True(tile.AccessibilityObject.State.HasFlag(AccessibleStates.Selected));
            Assert.Equal(OpsisStrings.T("ui.open"), tile.AccessibilityObject.DefaultAction);
            tile.AccessibilityObject.DoDefaultAction();
            Assert.Equal(1, clicks);
            tile.Selected = false;
            Assert.False(tile.AccessibilityObject.State.HasFlag(AccessibleStates.Selected));
            tile.Enabled = false;
            tile.AccessibilityObject.DoDefaultAction();
            Assert.Equal(1, clicks);
            tile.Enabled = true;
            tile.Visible = false;
            tile.AccessibilityObject.DoDefaultAction();
            Assert.Equal(1, clicks);
        });
    }

    [Theory]
    [InlineData(Keys.Enter)]
    [InlineData(Keys.Space)]
    public void MediaTileHandledKeyboardEventDoesNotActivate(Keys key)
    {
        Sta.Run(() =>
        {
            using var tile = new OpsisMediaTile { Text = "Book" };
            using var form = Sta.Host(tile);
            int clicks = 0;
            tile.Click += (_, _) => clicks++;
            tile.KeyDown += (_, e) => e.Handled = true;
            Sta.Key(tile, key);
            Assert.Equal(0, clicks);
        });
    }

    [Fact]
    public void MediaTileHighContrastAndSmallGeometryPreserveBorrowedArtwork()
    {
        Sta.Run(() =>
        {
            var previous = OpsisTokens.HighContrastOverride;
            try
            {
                OpsisTokens.HighContrastOverride = true;
                using var artwork = new Bitmap(40, 60);
                using (var tile = new OpsisMediaTile { Artwork = artwork, Text = "Book", Status = "New" })
                using (var form = Sta.Host(tile))
                {
                    using var full = Sta.Render(tile);
                    Assert.Equal(SystemColors.Window.ToArgb(), full.GetPixel(full.Width - 1, full.Height - 1).ToArgb());
                    tile.Size = new Size(12, 12);
                    using var small = Sta.Render(tile);
                    Assert.Equal(12, small.Width);
                }
                Assert.Equal(40, artwork.Width);
            }
            finally { OpsisTokens.HighContrastOverride = previous; }
        });
    }

    [Fact]
    public void NonDismissableNoticeStaysVisible()
    {
        Sta.Run(() =>
        {
            using var notice = new OpsisNoticeBanner { CanDismiss = false };
            using var form = Sta.Host(notice);
            notice.Dismiss();
            Assert.True(notice.Visible);
        });
    }
}

[Collection("ui")]
public sealed class MotionReentrancyTests
{
    [Fact]
    public void RemovingEarlierTweenDoesNotAdvanceCurrentTweenTwice()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var a = new Tween();
            var b = new Tween();
            var c = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                a.To(1, 100);
                b.To(1, 100);
                c.To(1, 100);
                var calls = 0;
                c.Changed = () => { calls++; a.Stop(); };
                OpsisMotion.Step(10);
                Assert.Equal(1, calls);
                Assert.Equal(Tween.Ease(0.1f), c.Value);
                Assert.Equal(Tween.Ease(0.1f), b.Value);
                Assert.False(a.Running);
            }
            finally
            {
                a.Stop(); b.Stop(); c.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void NestedStepDoesNotAdvanceFrameAgain()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.To(1, 100);
                var calls = 0;
                tween.Changed = () => { if (++calls == 1) OpsisMotion.Step(10); };
                OpsisMotion.Step(10);
                Assert.Equal(1, calls);
                Assert.Equal(Tween.Ease(0.1f), tween.Value);
            }
            finally
            {
                tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void RestartedTweenWaitsUntilNextFrame(bool stopFirst)
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var target = new Tween();
            var trigger = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                target.To(1, 100);
                trigger.To(1, 100);
                trigger.Changed = () =>
                {
                    trigger.Changed = null;
                    if (stopFirst) target.Stop();
                    target.To(2, 100);
                };
                OpsisMotion.Step(10);
                Assert.Equal(0f, target.Value);
                Assert.True(target.Running);
                OpsisMotion.Step(10);
                Assert.Equal(2f * Tween.Ease(0.1f), target.Value);
            }
            finally
            {
                target.Stop(); trigger.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void CompletingTweenCanRestartItselfWithoutLosingRegistration()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.To(1, 10);
                tween.Changed = () =>
                {
                    if (tween.Running) return;
                    tween.Changed = null;
                    tween.To(0, 100);
                };
                OpsisMotion.Step(10);
                Assert.True(tween.Running);
                Assert.Equal(1f, tween.Value);
                OpsisMotion.Step(10);
                Assert.Equal(1f - Tween.Ease(0.1f), tween.Value);
                OpsisMotion.Step(100);
                Assert.False(tween.Running);
                Assert.Equal(0f, tween.Value);
            }
            finally
            {
                tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void NewTweenCreatedDuringCallbackStartsOnNextFrame()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var trigger = new Tween();
            var added = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                trigger.To(1, 100);
                trigger.Changed = () => added.To(1, 100);
                OpsisMotion.Step(10);
                Assert.True(added.Running);
                Assert.Equal(0f, added.Value);
                OpsisMotion.Step(10);
                Assert.Equal(Tween.Ease(0.1f), added.Value);
            }
            finally
            {
                trigger.Stop(); added.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void ThrowingCompletionCallbackDoesNotLeakStoppedTween()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.To(1, 10);
                tween.Changed = () => throw new InvalidOperationException("test callback");
                Assert.Throws<InvalidOperationException>(() => OpsisMotion.Step(10));
                Assert.False(tween.Running);
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
                tween.Changed = null;
                tween.To(0, 10);
                OpsisMotion.Step(10);
                Assert.False(tween.Running);
                Assert.Equal(0f, tween.Value);
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally
            {
                tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }
    [Fact]
    public void ThrowingTweenCannotStarveOtherControlsInTheSameFrame()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            var healthy = new Tween();
            var failing = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                healthy.To(1, 100);
                failing.To(1, 100);
                failing.Changed = () => throw new InvalidOperationException("frame failure");
                var error = Assert.Throws<InvalidOperationException>(() => OpsisMotion.Step(10));
                Assert.Equal("frame failure", error.Message);
                Assert.Equal(Tween.Ease(0.1f), healthy.Value);
                Assert.True(healthy.Running);
                Assert.True(failing.Running);
                failing.Changed = null;
                OpsisMotion.Step(90);
                Assert.Equal(1f, healthy.Value);
                Assert.Equal(1f, failing.Value);
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally
            {
                healthy.Stop(); failing.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void MultipleFailedCallbacksAreReportedAfterCompletingTheWholeFrame()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            var healthy = new Tween();
            var first = new Tween();
            var second = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                healthy.To(1, 10);
                first.To(1, 10);
                second.To(1, 10);
                first.Changed = () => throw new InvalidOperationException("first");
                second.Changed = () => throw new ArgumentException("second");
                var error = Assert.Throws<AggregateException>(() => OpsisMotion.Step(10));
                Assert.Equal(2, error.InnerExceptions.Count);
                Assert.Contains(error.InnerExceptions, e => e is InvalidOperationException && e.Message == "first");
                Assert.Contains(error.InnerExceptions, e => e is ArgumentException && e.Message == "second");
                Assert.Equal(1f, healthy.Value);
                Assert.False(healthy.Running);
                Assert.False(first.Running);
                Assert.False(second.Running);
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally
            {
                healthy.Stop(); first.Stop(); second.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }
}

[Collection("ui")]
public sealed class MotionSpringTests
{
    [Fact]
    public void SpringIsFrameIndependentBeforeSettlement()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var whole = new Tween();
            var split = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                whole.SpringTo(1, 200);
                OpsisMotion.Step(80);
                float expected = whole.Value;
                whole.Stop();
                split.SpringTo(1, 200);
                OpsisMotion.Step(40);
                OpsisMotion.Step(40);
                Assert.InRange(Math.Abs(expected - split.Value), 0f, 0.00001f);
                Assert.InRange(split.Value, 0.1f, 0.99f);
                OpsisMotion.Step(400);
                Assert.Equal(1f, split.Value);
                Assert.False(split.Running);
            }
            finally
            {
                whole.Stop(); split.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void SpringRetargetKeepsPositionAndInitialVelocity()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.SpringTo(1, 200);
                OpsisMotion.Step(20);
                var visible = tween.Value;
                tween.SpringTo(0, 200);
                Assert.Equal(visible, tween.Value);
                OpsisMotion.Step(1);
                Assert.True(tween.Value > visible); // previous momentum persists
                OpsisMotion.Step(400);
                Assert.Equal(0f, tween.Value);
                Assert.False(tween.Running);
            }
            finally
            {
                tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void SpringSharesReducedMotionAndRejectsNonfiniteTargets()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.SpringTo(1, 200);
                OpsisMotion.Step(10);
                Assert.Throws<ArgumentOutOfRangeException>(() => tween.SpringTo(float.NaN, 200));
                Assert.Equal(1f, tween.Target);
                OpsisMotion.EnabledOverride = false;
                OpsisMotion.Step(1);
                Assert.Equal(1f, tween.Value);
                Assert.False(tween.Running);
                tween.SpringTo(0, 200);
                Assert.Equal(0f, tween.Value);
                Assert.False(tween.Running);
            }
            finally
            {
                tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void FlatButtonUsesBoundedSpringHoverAndStopsOnDisposal()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            using var button = new HoverButton();
            try
            {
                OpsisMotion.EnabledOverride = true;
                button.EnterHover();
                OpsisMotion.Step(16);
                Assert.InRange(button.HoverAmount, 0.001f, 0.999f);
                button.LeaveHover();
                for (int i = 0; i < 40; i++)
                {
                    OpsisMotion.Step(16);
                    Assert.InRange(button.HoverAmount, 0f, 1f);
                }
                Assert.Equal(0f, button.HoverAmount);
                button.EnterHover();
                button.Dispose();
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally { OpsisMotion.EnabledOverride = previous; }
        });
    }

    [Theory]
    [InlineData(80, 7)]
    [InlineData(200, 16)]
    [InlineData(500, 33)]
    public void RestingSpringApproachesTargetWithoutOvershoot(int response, int step)
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.SpringTo(1, response);
                float last = tween.Value;
                for (int elapsed = 0; elapsed < response * 2 + step; elapsed += step)
                {
                    OpsisMotion.Step(step);
                    Assert.InRange(tween.Value, last, 1f);
                    last = tween.Value;
                }
                Assert.Equal(1f, tween.Value);
                Assert.False(tween.Running);
                tween.SpringTo(0, response);
                OpsisMotion.Step(step);
                float current = tween.Value;
                tween.To(0.5f, 100);
                Assert.Equal(current, tween.Value);
                OpsisMotion.Step(100);
                Assert.Equal(0.5f, tween.Value);
                Assert.False(tween.Running);
            }
            finally
            {
                tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Fact]
    public void InvalidInputsDoNotCancelOrPoisonExistingTransition()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.SpringTo(1, 200);
                OpsisMotion.Step(20);
                var visible = tween.Value;
                foreach (var bad in new[] { float.NaN, float.PositiveInfinity, float.NegativeInfinity })
                {
                    Assert.Throws<ArgumentOutOfRangeException>(() => tween.To(bad, 100));
                    Assert.Throws<ArgumentOutOfRangeException>(() => tween.Snap(bad));
                    Assert.Throws<ArgumentOutOfRangeException>(() => tween.Loop(100, false, bad));
                    Assert.Throws<ArgumentOutOfRangeException>(() => tween.SpringTo(bad, 100));
                    Assert.Equal(visible, tween.Value);
                    Assert.Equal(1f, tween.Target);
                    Assert.True(tween.Running);
                }
                OpsisMotion.Step(20);
                Assert.True(tween.Value > visible);
            }
            finally { tween.Stop(); OpsisMotion.EnabledOverride = previous; }
        });
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void FiniteExtremeEndpointsNeverProduceNonfiniteFrames(bool useSpring)
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var tween = new Tween();
            try
            {
                OpsisMotion.EnabledOverride = true;
                tween.Snap(-float.MaxValue);
                if (useSpring) tween.SpringTo(float.MaxValue, 200);
                else tween.To(float.MaxValue, 200);
                for (int i = 0; i < 50; i++)
                {
                    OpsisMotion.Step(10);
                    Assert.True(float.IsFinite(tween.Value));
                }
                Assert.Equal(float.MaxValue, tween.Value);
                Assert.False(tween.Running);
            }
            finally { tween.Stop(); OpsisMotion.EnabledOverride = previous; }
        });
    }

    [Fact]
    public void SeededMixedTransitionsRetainFiniteValuesAndReleaseTheHub()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            var tweens = Enumerable.Range(0, 40).Select(_ => new Tween()).ToArray();
            var rng = new Random(260126);
            try
            {
                for (int i = 0; i < 2000; i++)
                {
                    OpsisMotion.EnabledOverride = i % 23 != 0;
                    var tween = tweens[rng.Next(tweens.Length)];
                    float value = rng.Next(-100, 101) / 10f;
                    int duration = rng.Next(1, 401);
                    switch (rng.Next(6))
                    {
                        case 0: tween.SpringTo(value, duration); break;
                        case 1: tween.To(value, duration); break;
                        case 2: tween.Loop(duration, i % 2 == 0, value); break;
                        case 3: tween.Snap(value); break;
                        case 4: tween.Stop(); break;
                        default: tween.SpringTo(tween.Target, duration); break;
                    }
                    OpsisMotion.Step(rng.Next(0, 101));
                    Assert.All(tweens, t => Assert.True(float.IsFinite(t.Value)));
                    Assert.Equal(baseline + tweens.Count(t => t.Running), OpsisMotion.ActiveCount);
                }
                OpsisMotion.EnabledOverride = false;
                OpsisMotion.Step(1);
                Assert.All(tweens, t => Assert.False(t.Running));
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally
            {
                foreach (var tween in tweens) tween.Stop();
                OpsisMotion.EnabledOverride = previous;
            }
        });
    }

    [Theory]
    [InlineData("disable")]
    [InlineData("hide")]
    [InlineData("dispose")]
    [InlineData("reverse")]
    public void MouseEnterCallbackCannotRestartAnInvalidatedHover(string action)
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            using var button = new HoverButton();
            try
            {
                OpsisMotion.EnabledOverride = true;
                button.MouseEnter += (_, _) =>
                {
                    switch (action)
                    {
                        case "disable": button.Enabled = false; break;
                        case "hide": button.Visible = false; break;
                        case "dispose": button.Dispose(); break;
                        case "reverse": button.LeaveHover(); break;
                    }
                };
                button.EnterHover();
                OpsisMotion.Step(16);
                Assert.Equal(0f, button.HoverAmount);
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally { OpsisMotion.EnabledOverride = previous; }
        });
    }

    [Fact]
    public void HandleRecreationClearsHoverAndReleasesTimer()
    {
        Sta.Run(() =>
        {
            var previous = OpsisMotion.EnabledOverride;
            var baseline = OpsisMotion.ActiveCount;
            using var button = new HoverButton();
            try
            {
                OpsisMotion.EnabledOverride = true;
                _ = button.Handle;
                button.EnterHover();
                OpsisMotion.Step(16);
                Assert.True(button.HoverAmount > 0);
                button.RecreateNativeHandle();
                Assert.Equal(0f, button.HoverAmount);
                Assert.Equal(baseline, OpsisMotion.ActiveCount);
            }
            finally { OpsisMotion.EnabledOverride = previous; }
        });
    }

    private sealed class HoverButton : FlatButton
    {
        public void EnterHover() => OnMouseEnter(EventArgs.Empty);
        public void LeaveHover() => OnMouseLeave(EventArgs.Empty);
        public void RecreateNativeHandle() => RecreateHandle();
    }
}
