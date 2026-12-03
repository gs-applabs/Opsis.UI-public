using Xunit;

namespace Opsis.UI.Tests;

[Collection("strings")]
public sealed class Shared041Tests
{
    private sealed class Res : IDisposable { public bool Disposed; public void Dispose() => Disposed = true; }

    [Fact]
    public void BoundedCacheEvictsLeastRecentlyUsedAndDisposes()
    {
        var c = new BoundedCache<int, Res>(2);
        var a = c.GetOrAdd(1, _ => new Res()); var b = c.GetOrAdd(2, _ => new Res());
        c.TryGet(1, out _);                    // 1 is now the most recent
        var d = c.GetOrAdd(3, _ => new Res()); // evicts 2
        Assert.Equal(2, c.Count);
        Assert.True(b.Disposed); Assert.False(a.Disposed); Assert.False(d.Disposed);
        Assert.False(c.TryGet(2, out _));
        c.Set(1, new Res());                   // replacing disposes the old value
        Assert.True(a.Disposed);
        c.Clear();
        Assert.True(d.Disposed); Assert.Equal(0, c.Count);
    }

    [Fact]
    public void BoundedCacheNeverExceedsCapacityUnderThreads()
    {
        var c = new BoundedCache<int, Res>(10);
        Parallel.For(0, 2000, i => c.GetOrAdd(i % 50, _ => new Res()));
        Assert.True(c.Count <= 10);
        c.Dispose();
        Assert.Equal(0, c.Count);
    }

    [Fact]
    public void BoundedCacheRejectsZeroCapacity() => Assert.Throws<ArgumentOutOfRangeException>(() => new BoundedCache<int, int>(0));

    [Fact]
    public void DebouncerRunsOnceForABurstAndStopsAfterDispose()
    {
        var n = 0;
        using (var d = new Debouncer(60, () => Interlocked.Increment(ref n)))
        {
            for (var i = 0; i < 10; i++) { d.Trigger(); Thread.Sleep(10); }
            Assert.True(SpinWait.SpinUntil(() => Volatile.Read(ref n) >= 1, TimeSpan.FromSeconds(5)), "Debouncer callback did not run");
            Thread.Sleep(100); // no duplicate run after the burst
            Assert.Equal(1, n);
            d.Trigger(); d.Cancel(); Thread.Sleep(150);
            Assert.Equal(1, n);
        }
        var m = 0;
        var e = new Debouncer(30, () => m++);
        e.Trigger(); e.Dispose(); Thread.Sleep(120);
        Assert.Equal(0, m);
    }

    [Theory]
    [InlineData(GlassTier.High, false, false, true, true, true, true, false)]
    [InlineData(GlassTier.High, true, false, true, true, true, false, false)]   // battery: no shadows
    [InlineData(GlassTier.Low, false, false, true, false, false, false, true)]
    [InlineData(GlassTier.High, false, true, true, false, false, false, true)]  // user reduced
    [InlineData(GlassTier.Medium, false, false, false, false, true, false, true)] // Windows animations off
    public void EffectsPolicyFollowsTierBatteryUserAndWindows(GlassTier tier, bool battery, bool reduced, bool sysAnim, bool anim, bool transp, bool shadows, bool reducedMotion)
    {
        var p = EffectsPolicy.Resolve(tier, battery, reduced, sysAnim);
        Assert.Equal(anim, p.Animations); Assert.Equal(transp, p.Transparency); Assert.Equal(shadows, p.Shadows); Assert.Equal(reducedMotion, p.ReducedMotion);
    }

    [Fact]
    public void ReducedEffectsTurnsGlassOffWithItsOwnReason()
    {
        GlassEnvironment.TransparencyEnabledOverride = () => true; GlassEnvironment.HighContrastOverride = () => false;
        try
        {
            var s = GlassState.Resolve(new GlassSettings { Mode = "Glass", ReducedEffects = true });
            Assert.False(s.Active);
            Assert.Equal(GlassOffReason.ReducedEffects, s.Reason);
        }
        finally { GlassEnvironment.TransparencyEnabledOverride = null; GlassEnvironment.HighContrastOverride = null; }
    }

    [Fact]
    public void SettingsStoreWatchSeesAnotherWriterOnce()
    {
        var path = Path.Combine(Path.GetTempPath(), "opsisui-w-" + Guid.NewGuid().ToString("N"), "s.json");
        var store = new SettingsStore<Cfg>(path);
        store.Save(new Cfg());
        var hits = 0;
        using (store.Watch(() => Interlocked.Increment(ref hits)))
        {
            Thread.Sleep(100);
            store.Save(new Cfg { Size = 9 });
            Assert.True(SpinWait.SpinUntil(() => Volatile.Read(ref hits) >= 1, TimeSpan.FromSeconds(5)), "File watcher never observed the save");
            Thread.Sleep(350); // allow additional coalesced notifications to settle
        }
        Assert.InRange(hits, 1, 3); // a burst of file events collapses into (about) one call
    }

    private sealed class Cfg { public int Size { get; set; } = 1; }
}

[Collection("strings")]
public sealed class Shared042Tests
{
    [Fact]
    public void AppOwnedThemeIsNotReplacedWhenManageThemeIsOff()
    {
        GlassEnvironment.TransparencyEnabledOverride = () => true; GlassEnvironment.HighContrastOverride = () => false; GlassEnvironment.Windows11Override = () => true;
        var own = OpsisPalette.Light;
        var before = OpsisTheme.Current;
        OpsisTheme.Use(own);
        var notified = 0; void N() => notified++;
        OpsisTheme.Changed += N;
        GlassManager.ManageTheme = false;
        try
        {
            GlassManager.Apply(new GlassSettings { Mode = "Glass" });
            Assert.Same(own, OpsisTheme.Current);        // the app's own theme object stays
            Assert.True(GlassManager.State.Active);
            Assert.True(notified >= 1);                  // but the controls are told to repaint
        }
        finally
        {
            GlassManager.ManageTheme = true; OpsisTheme.Changed -= N; GlassManager.Apply(new GlassSettings()); OpsisTheme.Use(before);
            GlassEnvironment.TransparencyEnabledOverride = null; GlassEnvironment.HighContrastOverride = null; GlassEnvironment.Windows11Override = null;
        }
    }
}
