using Xunit;

namespace Opsis.UI.Tests;

[Collection("ui")]
public sealed class CustomBalloonTests
{
    [Theory]
    [InlineData(0, 0, 1920, 1040, 420, 250)]
    [InlineData(-1600, -200, 1600, 900, 840, 500)]
    [InlineData(100, 100, 180, 90, 840, 500)]
    public void BalloonIsContainedInSelectedWorkArea(int x, int y, int w, int h, int desiredW, int desiredH)
    {
        var area = new Rectangle(x, y, w, h);
        var placed = CustomBalloonPresenter.Place(area, new Size(desiredW, desiredH), 8);
        Assert.True(area.Contains(placed));
        Assert.Equal(area.Right - 8, placed.Right);
        Assert.Equal(area.Bottom - 8, placed.Bottom);
        Assert.True(placed.Width > 0 && placed.Height > 0);
    }

    [Fact]
    public void ActionSnapshotDoesNotFollowCallerMutations()
    {
        var actions = new List<NotificationAction> { new("Install", () => { }, true) };
        var snapshot = CustomBalloonPresenter.SnapshotActions(actions);
        actions.Clear();
        Assert.Single(snapshot);
        Assert.Equal("Install", snapshot[0].Label);
        Assert.Throws<ArgumentException>(() => CustomBalloonPresenter.SnapshotActions(
            Enumerable.Repeat(new NotificationAction("Action", () => { }), 5).ToArray()));
        Assert.Throws<ArgumentException>(() => CustomBalloonPresenter.SnapshotActions(
            new[] { new NotificationAction("A", () => { }, true), new NotificationAction("B", () => { }, true) }));
    }

    [Fact]
    public void InformationalActionKeepsBalloonOpenAndRejectsNestedActivation()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            int calls = 0;
            using var presenter = new CustomBalloonPresenter();
            FlatButton? actionButton = null;
            var actions = new[] { new NotificationAction("Notes", () =>
            {
                calls++;
                actionButton!.PerformClick();
            }) { CloseOnInvoke = false } };
            Assert.True(presenter.TryShow(new NotificationMessage("notes:1", "Update", "Notes"), "Application", icon, actions));
            var window = Application.OpenForms.OfType<CustomBalloonPresenter.BalloonWindow>().Single();
            static IEnumerable<Control> Children(Control c) => c.Controls.Cast<Control>().SelectMany(child => new[] { child }.Concat(Children(child)));
            actionButton = Children(window).OfType<FlatButton>().Single(b => b.Text == "Notes");
            actionButton.PerformClick();
            Assert.Equal(1, calls);
            Assert.True(presenter.IsShowing);
        });
    }

    [Fact]
    public void VisibleBalloonUpdatesDirectionWhenLanguageChanges()
    {
        Sta.Run(() =>
        {
            var previous = OpsisStrings.Language;
            try
            {
                OpsisStrings.Language = "en";
                using var icon = (Icon)SystemIcons.Information.Clone();
                using var presenter = new CustomBalloonPresenter();
                Assert.True(presenter.TryShow(new NotificationMessage("rtl:1", "Title", "Body"), "Application", icon));
                var window = Application.OpenForms.OfType<CustomBalloonPresenter.BalloonWindow>().Single();
                Assert.True(window.Visible);
                Assert.Equal(RightToLeft.No, window.RightToLeft);
                OpsisStrings.Language = "ar";
                Application.DoEvents();
                Assert.Equal(RightToLeft.Yes, window.RightToLeft);
                OpsisStrings.Language = "en";
                Application.DoEvents();
                Assert.Equal(RightToLeft.No, window.RightToLeft);
            }
            finally { OpsisStrings.Language = previous; }
        });
    }

    [Fact]
    public void HiddenBalloonIsDisposedBeforeReplacement()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            using var presenter = new CustomBalloonPresenter();
            var message = new NotificationMessage("hidden:1", "Title", "Body");
            Assert.True(presenter.TryShow(message, "Application", icon));
            var first = Application.OpenForms.OfType<CustomBalloonPresenter.BalloonWindow>().Single();
            first.Hide();
            Assert.False(presenter.IsShowing);
            Assert.True(presenter.TryShow(message with { EventId = "hidden:2" }, "Application", icon));
            Assert.True(first.IsDisposed);
            Assert.Single(Application.OpenForms.OfType<CustomBalloonPresenter.BalloonWindow>());
        });
    }

    [Fact]
    public void HostActionEnumerationCannotAdmitNestedBalloon()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            using var presenter = new CustomBalloonPresenter();
            var message = new NotificationMessage("outer:1", "Title", "Body");
            bool? nested = null;
            var actions = new CallbackActions(() => nested =
                presenter.TryShow(message with { EventId = "inner:1" }, "Application", icon));
            Assert.True(presenter.TryShow(message, "Application", icon, actions));
            Assert.Equal(false, nested);
            Assert.Single(Application.OpenForms.OfType<CustomBalloonPresenter.BalloonWindow>());
        });
    }

    [Fact]
    public void DisposalDuringActionEnumerationPreventsPresentation()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            using var presenter = new CustomBalloonPresenter();
            var actions = new CallbackActions(presenter.Dispose);
            Assert.False(presenter.TryShow(new NotificationMessage("dispose:1", "Title", "Body"),
                "Application", icon, actions));
            Assert.False(presenter.IsShowing);
            Assert.Empty(Application.OpenForms.OfType<CustomBalloonPresenter.BalloonWindow>());
        });
    }

    private sealed class CallbackActions(Action callback) : IReadOnlyList<NotificationAction>
    {
        private readonly NotificationAction action = new("Notes", () => { });
        public int Count => 1;
        public NotificationAction this[int index] => index == 0 ? action : throw new ArgumentOutOfRangeException(nameof(index));
        public IEnumerator<NotificationAction> GetEnumerator()
        {
            callback();
            yield return action;
        }
        System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator() => GetEnumerator();
    }

    [Fact]
    public void DismissAndDisposeDoNotInvokeApplicationActionsOrDisposeBorrowedIcon()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            int invocations = 0;
            using var presenter = new CustomBalloonPresenter();
            var message = new NotificationMessage("update:1", "Update", "A new release is available");
            var actions = new[] { new NotificationAction("Install", () => invocations++, true) };
            Assert.True(presenter.TryShow(message, "Application", icon, actions));
            Assert.True(presenter.IsShowing);
            Assert.False(presenter.TryShow(message with { EventId = "update:2" }, "Application", icon, actions));
            presenter.Dispose();
            Assert.False(presenter.IsShowing);
            Assert.Equal(0, invocations);
            Assert.True(icon.Width > 0);
        });
    }

    [Fact]
    public void MisreportedActionCountCannotEnumerateBeyondLimit()
    {
        var actions = new MisreportedActions();
        Assert.Throws<ArgumentException>(() => CustomBalloonPresenter.SnapshotActions(actions));
        Assert.Equal(5, actions.Reads);
        Assert.True(actions.EnumeratorDisposed);
    }

    [Fact]
    public void FailedActionSnapshotDoesNotPreventNextPresentation()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            using var presenter = new CustomBalloonPresenter();
            var message = new NotificationMessage("bounded:1", "Title", "Body");
            Assert.Throws<ArgumentException>(() => presenter.TryShow(message, "Application", icon, new MisreportedActions()));
            Assert.False(presenter.IsShowing);
            Assert.True(presenter.TryShow(message, "Application", icon));
        });
    }

    [Fact]
    public void DirectPresentationRejectsInvalidSeverity()
    {
        Sta.Run(() =>
        {
            using var icon = (Icon)SystemIcons.Information.Clone();
            using var presenter = new CustomBalloonPresenter();
            var message = new NotificationMessage("invalid:1", "Title", "Body", (NotificationSeverity)99);
            Assert.Throws<ArgumentOutOfRangeException>(() => presenter.TryShow(message, "Application", icon));
            Assert.False(presenter.IsShowing);
        });
    }

    private sealed class MisreportedActions : IReadOnlyList<NotificationAction>
    {
        public int Reads { get; private set; }
        public bool EnumeratorDisposed { get; private set; }
        public int Count => 1;
        public NotificationAction this[int index] => new("Action", () => { });
        public IEnumerator<NotificationAction> GetEnumerator()
        {
            try
            {
                for (int i = 0; i < 6; i++)
                {
                    Reads++;
                    yield return this[i];
                }
            }
            finally { EnumeratorDisposed = true; }
        }
        System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator() => GetEnumerator();
    }
}
