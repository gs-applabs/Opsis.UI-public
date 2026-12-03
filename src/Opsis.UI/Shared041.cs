using Microsoft.Win32;

namespace Opsis.UI;

/// <summary>
/// A cache with a hard limit (plan 0.4d: "no cache without a maximum size"): least-recently-used entries are removed first and, when the value is
/// <see cref="IDisposable"/> (icons, bitmaps, thumbnails, favicons), disposed. Thread safe. Use it instead of a static <c>Dictionary</c>.
/// </summary>
public sealed class BoundedCache<TKey, TValue> : IDisposable where TKey : notnull
{
    private readonly object gate = new();
    private readonly Dictionary<TKey, LinkedListNode<(TKey Key, TValue Value)>> map = new();
    private readonly LinkedList<(TKey Key, TValue Value)> order = new();

    public BoundedCache(int capacity)
    {
        if (capacity < 1) throw new ArgumentOutOfRangeException(nameof(capacity));
        Capacity = capacity;
    }

    public int Capacity { get; }
    public int Count { get { lock (gate) return map.Count; } }

    public bool TryGet(TKey key, out TValue value)
    {
        lock (gate)
        {
            if (map.TryGetValue(key, out var node)) { order.Remove(node); order.AddFirst(node); value = node.Value.Value; return true; }
        }
        value = default!;
        return false;
    }

    /// <summary>Returns the cached value or creates it. <paramref name="create"/> runs outside the lock (no I/O under a lock); if two threads race, the loser's value is disposed.</summary>
    public TValue GetOrAdd(TKey key, Func<TKey, TValue> create)
    {
        if (TryGet(key, out var hit)) return hit;
        var made = create(key);
        lock (gate)
        {
            if (map.TryGetValue(key, out var existing)) { DisposeValue(made); order.Remove(existing); order.AddFirst(existing); return existing.Value.Value; }
            map[key] = order.AddFirst((key, made));
            Trim();
        }
        return made;
    }

    public void Set(TKey key, TValue value)
    {
        lock (gate)
        {
            if (map.TryGetValue(key, out var old)) { order.Remove(old); map.Remove(key); DisposeValue(old.Value.Value); }
            map[key] = order.AddFirst((key, value));
            Trim();
        }
    }

    public bool Remove(TKey key)
    {
        lock (gate)
        {
            if (!map.Remove(key, out var node)) return false;
            order.Remove(node); DisposeValue(node.Value.Value); return true;
        }
    }

    public void Clear()
    {
        lock (gate)
        {
            foreach (var e in order) DisposeValue(e.Value);
            order.Clear(); map.Clear();
        }
    }

    private void Trim()
    {
        while (map.Count > Capacity && order.Last is { } last)
        {
            order.RemoveLast(); map.Remove(last.Value.Key); DisposeValue(last.Value.Value);
        }
    }

    private static void DisposeValue(TValue? v) { if (v is IDisposable d) d.Dispose(); }

    public void Dispose() => Clear();
}

/// <summary>
/// One reusable timer for "do it once, soon, and not again for every event" (search boxes, saving a playlist, a toast that hides itself, resize).
/// <see cref="Trigger"/> restarts the wait; the action runs once on the thread that created it (UI context when there is one). Disposing stops it.
/// </summary>
public sealed class Debouncer : IDisposable
{
    private readonly Action action;
    private readonly System.Threading.Timer timer;
    private readonly SynchronizationContext? context;
    private int interval;
    private volatile bool disposed;

    public Debouncer(int milliseconds, Action action)
    {
        interval = Math.Max(1, milliseconds);
        this.action = action ?? throw new ArgumentNullException(nameof(action));
        // UI frameworks use STA threads; keep their context even when constructed before
        // Application.Run starts. Tests/services normally run on MTA threads whose
        // SynchronizationContext may not be pumping; callbacks run on the timer thread.
        context = Thread.CurrentThread.GetApartmentState() == ApartmentState.STA
            ? SynchronizationContext.Current : null;
        timer = new System.Threading.Timer(_ => Fire(), null, Timeout.Infinite, Timeout.Infinite);
    }

    public int Interval { get => interval; set => interval = Math.Max(1, value); }

    /// <summary>Starts (or restarts) the wait.</summary>
    public void Trigger() { if (!disposed) timer.Change(interval, Timeout.Infinite); }

    /// <summary>Cancels a pending run.</summary>
    public void Cancel() { if (!disposed) timer.Change(Timeout.Infinite, Timeout.Infinite); }

    private void Fire()
    {
        if (disposed) return;
        if (context != null) context.Post(_ => { if (!disposed) action(); }, null); else action();
    }

    public void Dispose() { disposed = true; timer.Dispose(); }
}

/// <summary>
/// What a window may animate or blur right now, one answer for every app (Kombos "reduced effects", Media Suite backgrounds, Glass): the user's "reduce effects"
/// choice, Windows' animation setting, battery and the performance tier. Neutral: inputs can be passed in, so tests and WPF apps can use it.
/// </summary>
public sealed record EffectsPolicy(bool Animations, bool Transparency, bool Shadows, bool ReducedMotion, string Reason)
{
    public static EffectsPolicy Resolve(GlassTier tier, bool onBattery, bool userReduced, bool systemAnimations)
    {
        if (userReduced) return new(false, false, false, true, "user");
        if (!systemAnimations) return new(false, tier != GlassTier.Low, false, true, "windows-animations-off");
        if (tier == GlassTier.Low) return new(false, false, false, true, "low-tier");
        if (onBattery) return new(tier == GlassTier.High, tier != GlassTier.Low, false, false, "battery");
        return new(true, true, tier == GlassTier.High, false, "");
    }

    /// <summary>The policy of this machine now (battery and Windows animation switch read live).</summary>
    public static EffectsPolicy Current(bool userReduced = false)
    {
        var battery = SystemInformation.PowerStatus.PowerLineStatus == PowerLineStatus.Offline;
        return Resolve(GlassEnvironment.MachineTier, battery, userReduced, SystemInformation.UIEffectsEnabled);
    }
}

/// <summary>Watches a settings file written by another app of the family (one source of truth, plan 6.5 OP): the callback runs once per change, on the UI thread when there is one.</summary>
public static class SettingsWatcher
{
    public static IDisposable Watch(string path, Action onChanged, int debounceMs = 250)
    {
        var full = Path.GetFullPath(path);
        var dir = Path.GetDirectoryName(full)!;
        Directory.CreateDirectory(dir);
        var debounce = new Debouncer(debounceMs, onChanged);
        var watcher = new FileSystemWatcher(dir, Path.GetFileName(full)) { NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.FileName | NotifyFilters.Size, EnableRaisingEvents = true };
        void Handler(object? s, FileSystemEventArgs e) => debounce.Trigger();
        watcher.Changed += Handler; watcher.Created += Handler; watcher.Renamed += (s, e) => debounce.Trigger();
        return new Handle(watcher, debounce);
    }

    private sealed class Handle : IDisposable
    {
        private readonly FileSystemWatcher watcher; private readonly Debouncer debounce;
        public Handle(FileSystemWatcher w, Debouncer d) { watcher = w; debounce = d; }
        public void Dispose() { watcher.EnableRaisingEvents = false; watcher.Dispose(); debounce.Dispose(); }
    }
}
