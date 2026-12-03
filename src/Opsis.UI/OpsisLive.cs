namespace Opsis.UI;

/// <summary>
/// Live change of theme and language without a restart and without a timer: <see cref="Bind"/> runs a refresh action whenever
/// <see cref="OpsisTheme.Changed"/> or <see cref="OpsisStrings.LanguageChanged"/> is raised, on the UI thread of the control,
/// and unsubscribes by itself when the control is disposed (the static events never keep a closed window alive).
/// </summary>
public static class OpsisLive
{
    /// <summary>Calls <paramref name="refresh"/> once now and after every theme/language change, until <paramref name="owner"/> is disposed.</summary>
    public static IDisposable Bind(Control owner, Action refresh, bool theme = true, bool language = true, bool runNow = true)
    {
        ArgumentNullException.ThrowIfNull(owner);
        ArgumentNullException.ThrowIfNull(refresh);
        var binding = new Binding(owner, refresh);
        if (theme) OpsisTheme.Changed += binding.Fire;
        if (language) OpsisStrings.LanguageChanged += binding.Fire;
        binding.Unhook = () => { OpsisTheme.Changed -= binding.Fire; OpsisStrings.LanguageChanged -= binding.Fire; };
        owner.Disposed += (_, _) => binding.Dispose();
        if (runNow) binding.Fire();
        return binding;
    }

    private sealed class Binding : IDisposable
    {
        private readonly Control owner;
        private readonly Action refresh;
        private int pending;
        public Action? Unhook;

        public Binding(Control owner, Action refresh) { this.owner = owner; this.refresh = refresh; }

        public void Fire()
        {
            if (owner.IsDisposed) return;
            if (!owner.IsHandleCreated || !owner.InvokeRequired) { Run(); return; }
            if (Interlocked.Exchange(ref pending, 1) == 1) return; // coalesce a burst of changes
            try { owner.BeginInvoke(new Action(() => { Interlocked.Exchange(ref pending, 0); Run(); })); }
            catch (InvalidOperationException) { Interlocked.Exchange(ref pending, 0); }
        }

        private void Run() { if (!owner.IsDisposed) refresh(); }

        public void Dispose() { Unhook?.Invoke(); Unhook = null; }
    }
}
