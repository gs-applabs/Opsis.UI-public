using Xunit;

namespace Opsis.UI.Tests;

[Collection("ui")]
public sealed class NotificationTests
{
    private static NotificationMessage Message(string id = "release:7.5") => new(id, "Update", "A new version is available");

    [Theory]
    [InlineData(NotificationChannel.Custom, true)]
    [InlineData(NotificationChannel.WindowsBalloon, true)]
    [InlineData(NotificationChannel.Custom, false)]
    [InlineData(NotificationChannel.WindowsBalloon, false)]
    public void OnlyTheSelectedChannelRuns(NotificationChannel channel, bool accept)
    {
        var router = new NotificationRouter();
        int custom = 0, windows = 0;
        var result = router.Present(Message(), channel,
            _ => { custom++; return accept; }, _ => { windows++; return accept; });
        Assert.Equal(accept ? NotificationResult.Accepted : NotificationResult.Unavailable, result);
        Assert.Equal(channel == NotificationChannel.Custom ? 1 : 0, custom);
        Assert.Equal(channel == NotificationChannel.WindowsBalloon ? 1 : 0, windows);
    }

    [Fact]
    public void ChannelChangeDoesNotRepeatAnAcceptedEvent()
    {
        var router = new NotificationRouter();
        Assert.Equal(NotificationResult.Accepted, router.Present(Message(), NotificationChannel.Custom, _ => true, _ => throw new Exception()));
        Assert.Equal(NotificationResult.Duplicate, router.Present(Message(), NotificationChannel.WindowsBalloon, _ => throw new Exception(), _ => throw new Exception()));
    }

    [Fact]
    public void FailureOrRefusalAllowsRetryWithoutAutomaticFallback()
    {
        var router = new NotificationRouter();
        Assert.Equal(NotificationResult.Unavailable, router.Present(Message(), NotificationChannel.Custom, _ => false, _ => throw new Exception()));
        Assert.Throws<InvalidOperationException>(() => router.Present(Message(), NotificationChannel.Custom, _ => throw new InvalidOperationException(), _ => throw new Exception()));
        Assert.Equal(NotificationResult.Accepted, router.Present(Message(), NotificationChannel.WindowsBalloon, _ => throw new Exception(), _ => true));
    }

    [Fact]
    public void ReentrantSameEventIsRejectedAndHistoryRemainsBounded()
    {
        var router = new NotificationRouter(2);
        Assert.Equal(NotificationResult.Accepted, router.Present(Message("a"), NotificationChannel.Custom, _ =>
        {
            Assert.Equal(NotificationResult.Unavailable, router.Present(Message("a"), NotificationChannel.WindowsBalloon, _ => throw new Exception(), _ => throw new Exception()));
            return true;
        }, _ => throw new Exception()));
        Assert.Equal(NotificationResult.Accepted, router.Present(Message("b"), NotificationChannel.Custom, _ => true, _ => false));
        Assert.Equal(NotificationResult.Accepted, router.Present(Message("c"), NotificationChannel.Custom, _ => true, _ => false));
        Assert.Equal(NotificationResult.Duplicate, router.Present(Message("b"), NotificationChannel.Custom, _ => throw new Exception(), _ => false));
        Assert.Equal(NotificationResult.Accepted, router.Present(Message("a"), NotificationChannel.Custom, _ => true, _ => false));
    }

    [Fact]
    public void PendingPresentationCannotBeMistakenForAnAcceptedDuplicate()
    {
        var router = new NotificationRouter();
        Assert.Equal(NotificationResult.Unavailable, router.Present(Message(), NotificationChannel.Custom, _ =>
        {
            Assert.Equal(NotificationResult.Unavailable, router.Present(Message(), NotificationChannel.WindowsBalloon, _ => false, _ => throw new Exception()));
            return false;
        }, _ => throw new Exception()));
        Assert.Equal(NotificationResult.Accepted, router.Present(Message(), NotificationChannel.WindowsBalloon, _ => false, _ => true));
    }

    [Fact]
    public void InvalidSeverityCannotReachEitherPresenter()
    {
        var router = new NotificationRouter();
        Assert.Throws<ArgumentOutOfRangeException>(() => router.Present(Message() with { Severity = (NotificationSeverity)99 },
            NotificationChannel.Custom, _ => throw new Exception(), _ => throw new Exception()));
    }

    [Fact]
    public void NativeBalloonRequiresExistingVisibleTrayIconAndBoundsUnicode()
    {
        Assert.False(WindowsBalloon.TryShow(null, Message()));
        Assert.False(WindowsBalloon.TryShow(null, Message(), 5000));
        Assert.Throws<ArgumentOutOfRangeException>(() => WindowsBalloon.TryShow(null, Message(), -1));
        Assert.Equal("…", WindowsBalloon.BoundText("long", 1));
        Assert.Throws<ArgumentOutOfRangeException>(() => WindowsBalloon.BoundText("long", 0));
        Sta.Run(() =>
        {
            using var icon = new NotifyIcon();
            Assert.False(WindowsBalloon.TryShow(icon, Message()));
            icon.Visible = true;
            Assert.False(WindowsBalloon.TryShow(icon, Message()));
        });
        Assert.Equal("abc", WindowsBalloon.BoundText("abc", 63));
        Assert.Equal(new string('x', 61) + "…", WindowsBalloon.BoundText(new string('x', 61) + "\U0001F600" + "end", 63));
        Assert.Equal(255, WindowsBalloon.BoundText(new string('x', 300), 255).Length);
    }

    [Theory]
    [InlineData("a\u0301bc", 2, "…")]
    [InlineData("a\u0301bc", 3, "a\u0301…")]
    [InlineData("x\U0001F1EC\U0001F1F7end", 5, "x…")]
    [InlineData("x\U0001F1EC\U0001F1F7end", 6, "x\U0001F1EC\U0001F1F7…")]
    [InlineData("x\U0001F469\u200D\U0001F4BBend", 6, "x…")]
    [InlineData("x\U0001F469\u200D\U0001F4BBend", 7, "x\U0001F469\u200D\U0001F4BB…")]
    [InlineData("a\u2708\uFE0Fbc", 3, "a…")]
    [InlineData("a\u2708\uFE0Fbc", 4, "a\u2708\uFE0F…")]
    public void NativeBalloonPreservesCompleteTextElements(string input, int limit, string expected)
    {
        var actual = WindowsBalloon.BoundText(input, limit);
        Assert.Equal(expected, actual);
        Assert.True(actual.Length <= limit);
    }
}
