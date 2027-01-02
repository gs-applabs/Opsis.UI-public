using System.Diagnostics;

namespace Opsis.UI;

/// <summary>
/// 0.5.0 animation engine. ONE shared timer per UI thread drives every running <see cref="Tween"/>; nothing is allocated per frame
/// (the tween objects live in the controls, the active list is a reused array). When animations are off (Windows "animation effects" off,
/// the user's reduce-motion choice, High Contrast) every tween jumps straight to its target.
/// </summary>
public static class OpsisMotion
{
    /// <summary>The user's own "reduce motion" switch of the host app.</summary>
    public static bool UserReduced { get; set; }

    /// <summary>Tests: true/false forces animations on/off; null = follow Windows.</summary>
    public static bool? EnabledOverride { get; set; }

    public static bool Enabled => EnabledOverride ?? (!UserReduced && !OpsisTokens.HighContrast && SystemInformation.UIEffectsEnabled);

    /// <summary>Frame interval of the shared timer (about 60 fps).</summary>
    public const int FrameMs = 16;

    [ThreadStatic] private static Hub? hub;

    private static Hub Get() => hub ??= new Hub();

    /// <summary>How many tweens run on this thread now (tests).</summary>
    public static int ActiveCount => hub?.Count ?? 0;

    internal static void Register(Tween t) => Get().Add(t);

    internal static void Unregister(Tween t) => hub?.Remove(t);

    /// <summary>Advances every running tween by <paramref name="ms"/> (what the timer does each tick). Public so the animation logic is testable without a screen.</summary>
    public static void Step(int ms) => hub?.Step(ms);

    private sealed class Hub
    {
        private Tween?[] items = new Tween?[16];
        private int count;
        private Tween?[] frame = new Tween?[16];
        private ulong[] frameGenerations = new ulong[16];
        private bool stepping;
        private System.Windows.Forms.Timer? timer;
        private long last;

        public int Count => count;

        public void Add(Tween t)
        {
            for (var i = 0; i < count; i++) if (ReferenceEquals(items[i], t)) return;
            if (count == items.Length) Array.Resize(ref items, count * 2);
            items[count++] = t;
            if (timer == null)
            {
                timer = new System.Windows.Forms.Timer { Interval = FrameMs };
                timer.Tick += (_, _) => TickNow();
            }
            if (!timer.Enabled) { last = Stopwatch.GetTimestamp(); timer.Start(); }
        }

        public void Remove(Tween t)
        {
            for (var i = 0; i < count; i++)
                if (ReferenceEquals(items[i], t)) { items[i] = items[--count]; items[count] = null; break; }
            if (count == 0) timer?.Stop();
        }

        private void TickNow()
        {
            if (stepping) return;
            var now = Stopwatch.GetTimestamp();
            var dt = (int)((now - last) * 1000 / Stopwatch.Frequency);
            last = now;
            Step(Math.Clamp(dt, 1, 100));
        }

        public void Step(int ms)
        {
            // Changed callbacks can remove or add tweens, including the current
            // tween. Iterate a reusable snapshot rather than the swap-remove list.
            if (stepping) return;
            stepping = true;
            var frameCount = count;
            List<Exception>? failures = null;
            try
            {
                if (frame.Length < frameCount)
                {
                    Array.Resize(ref frame, items.Length);
                    Array.Resize(ref frameGenerations, items.Length);
                }
                Array.Copy(items, frame, frameCount);
                for (var i = 0; i < frameCount; i++)
                    frameGenerations[i] = frame[i]!.Generation;
                for (var i = frameCount - 1; i >= 0; i--)
                {
                    var t = frame[i];
                    // A callback may restart a tween that has not yet been visited.
                    // Its new transition begins on the next frame, not this one.
                    if (t == null || !t.Running || t.Generation != frameGenerations[i]) continue;
                    try
                    {
                        t.Advance(ms);
                    }
                    catch (Exception ex)
                    {
                        // A broken control must not starve the rest of this
                        // frame. Retain the error for the owning UI thread.
                        (failures ??= new()).Add(ex);
                    }
                    finally
                    {
                        // A completion callback can throw after setting Running
                        // to false. Do not retain that stopped tween in the hub.
                        if (!t.Running) Remove(t);
                    }
                }
            }
            finally
            {
                Array.Clear(frame, 0, frameCount);
                stepping = false;
            }
            if (failures is { Count: 1 })
                System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(failures[0]).Throw();
            if (failures is { Count: > 1 })
                throw new AggregateException("Motion frame callbacks failed.", failures);
        }
    }
}

/// <summary>One animated number (0..1 by default). Owned by a control, reused for every animation of it: <see cref="To"/> allocates nothing.</summary>
public sealed class Tween
{
    private float from, target;
    private int duration, elapsed;
    private bool loop, pingPong, forward = true;
    private float loopStaticValue;
    private bool spring;
    private double springPosition, springVelocity, springRate, springTolerance;
    internal ulong Generation { get; private set; }

    /// <summary>Called after every change of <see cref="Value"/> (usually <c>Invalidate</c>).</summary>
    public Action? Changed { get; set; }

    public float Value { get; private set; }

    public float Target => target;

    public bool Running { get; private set; }

    /// <summary>Starts a smooth move to <paramref name="to"/> in <paramref name="ms"/> milliseconds, from the current value (so a reversed hover is smooth, not a jump).</summary>
    public void To(float to, int ms)
    {
        RequireFinite(to, nameof(to));
        bool wasLooping = loop || spring;
        loop = spring = false;
        springVelocity = 0;
        if (!OpsisMotion.Enabled || ms <= 0) { Snap(to); return; }
        // A loop may already have the same target but a different duration,
        // phase and direction. A finite transition must start from its visible value.
        if (!wasLooping && to == target && (Running || Value == to)) return;
        Generation++;
        from = Value; target = to; duration = ms; elapsed = 0;
        Start();
    }

    /// <summary>
    /// Opt-in critically damped spring, preserving the visible position and velocity
    /// when a running spring is retargeted. The response is in milliseconds (1..60000);
    /// reduced motion or a nonpositive response snaps immediately.
    /// </summary>
    public void SpringTo(float to, int responseMs)
    {
        RequireFinite(to, nameof(to));
        if (!OpsisMotion.Enabled || responseMs <= 0 || !float.IsFinite(Value)) { Snap(to); return; }
        responseMs = Math.Min(responseMs, 60000);
        if (spring && Running && target == to && duration == responseMs) return;

        double velocity = spring && Running ? springVelocity : 0;
        if (Value == to && velocity == 0) { Snap(to); return; }
        Generation++;
        loop = false;
        spring = true;
        springPosition = Value;
        springVelocity = velocity;
        target = to;
        duration = responseMs;
        elapsed = 0;
        springRate = 10000d / responseMs;
        springTolerance = Math.Max(0.00001, Math.Abs(springPosition - target) * 0.001);
        Start();
    }

    /// <summary>Jumps to a value with no animation.</summary>
    public void Snap(float to)
    {
        RequireFinite(to, nameof(to));
        Stop();
        loop = spring = false;
        springVelocity = 0;
        from = target = Value = to;
        Changed?.Invoke();
    }

    /// <summary>Repeats 0 -> 1 forever (marquee), or 0 -> 1 -> 0 with <paramref name="pingPong"/> (pulse). With animations off it stays at <paramref name="staticValue"/>.</summary>
    public void Loop(int ms, bool pingPong, float staticValue)
    {
        RequireFinite(staticValue, nameof(staticValue));
        if (!OpsisMotion.Enabled) { Snap(staticValue); return; }
        Generation++;
        loopStaticValue = staticValue;
        spring = false;
        springVelocity = 0;
        loop = true; this.pingPong = pingPong; forward = true;
        from = 0; target = 1; duration = Math.Max(1, ms); elapsed = 0; Value = 0;
        Start();
    }

    public void Stop()
    {
        if (!Running) return;
        Generation++;
        Running = false;
        spring = false;
        springVelocity = 0;
        OpsisMotion.Unregister(this);
    }

    private void Start()
    {
        if (Running) return;
        Running = true;
        OpsisMotion.Register(this);
    }

    /// <summary>Easing: cubic ease-out (a quick start that settles softly, like a hover lift).</summary>
    public static float Ease(float t) { t = Math.Clamp(t, 0f, 1f); var u = 1f - t; return 1f - u * u * u; }

    /// <summary>Advances by <paramref name="ms"/>; false when finished (the engine drops it).</summary>
    internal bool Advance(int ms)
    {
        if (!OpsisMotion.Enabled)
        {
            Value = loop ? loopStaticValue : target;
            loop = spring = false;
            springVelocity = 0;
            Running = false;
            Changed?.Invoke();
            return Running;
        }
        if (spring) return AdvanceSpring(ms);
        long total = (long)elapsed + Math.Max(0, ms);
        if (loop)
        {
            if (pingPong && (total / duration) % 2 != 0) forward = !forward;
            elapsed = (int)(total % duration);
            var p = (float)elapsed / duration;
            if (pingPong) p = Ease(p);
            Value = pingPong ? (forward ? p : 1f - p) : p;
            Changed?.Invoke();
            return true;
        }
        elapsed = (int)Math.Min(total, duration);
        var t = (float)elapsed / duration;
        if (t >= 1f) { Value = target; Running = false; Changed?.Invoke(); return Running; }
        // The difference between two finite float endpoints can exceed float.MaxValue.
        // Evaluate that exceptional interval in double precision; keep legacy rounding otherwise.
        var delta = target - from;
        var eased = Ease(t);
        Value = float.IsFinite(delta)
            ? from + delta * eased
            : (float)((double)from + ((double)target - from) * eased);
        Changed?.Invoke();
        return true;
    }

    private static void RequireFinite(float value, string name)
    {
        if (!float.IsFinite(value)) throw new ArgumentOutOfRangeException(name);
    }

    private bool AdvanceSpring(int ms)
    {
        // Exact solution of x'' + 2*w*x' + w*w*x = 0 over the frame interval.
        // Store the position in double precision; visible consumers still receive float.
        // This is a general critically damped oscillator, not a second animation hub.
        var remaining = Math.Max(0, duration * 2 - elapsed);
        var step = Math.Min(Math.Max(0, ms), remaining);
        var seconds = step * 0.001;
        double displacement = springPosition - target;
        double rate = springRate;
        double decay = Math.Exp(-rate * seconds);
        double slope = springVelocity + rate * displacement;
        double nextDisplacement = (displacement + slope * seconds) * decay;
        springVelocity = (springVelocity - rate * slope * seconds) * decay;
        springPosition = target + nextDisplacement;
        elapsed += step;

        if (elapsed >= duration * 2 ||
            (Math.Abs(nextDisplacement) <= springTolerance && Math.Abs(springVelocity) <= springRate * springTolerance))
        {
            Value = target;
            spring = false;
            springVelocity = 0;
            Running = false;
        }
        else
        {
            Value = (float)Math.Clamp(springPosition, -(double)float.MaxValue, (double)float.MaxValue);
        }
        Changed?.Invoke();
        return Running;
    }
}
