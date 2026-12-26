namespace Opsis.UI;

/// <summary>
/// Live change of theme and language without a restart or timer. Bind on the
/// owning UI thread; background notifications are coalesced and dispatched
/// there. Notifications received before handle creation are deferred.
/// </summary>
public static class OpsisLive
{
    /// <summary>Calls <paramref name="refresh"/> once now and after theme/language changes,
    /// until the binding or its owner is disposed. Bind on the control's owning thread.</summary>
    public static IDisposable Bind(Control owner, Action refresh, bool theme = true, bool language = true, bool runNow = true)
    {
        ArgumentNullException.ThrowIfNull(owner);
        ArgumentNullException.ThrowIfNull(refresh);
        ObjectDisposedException.ThrowIf(owner.IsDisposed || owner.Disposing, owner);
        if (owner.InvokeRequired) throw new InvalidOperationException("Bind must run on the control's owning UI thread.");
        var binding = new Binding(owner, refresh, theme, language);
        try
        {
            if (runNow) binding.Fire();
            return binding;
        }
        catch
        {
            binding.Dispose();
            throw;
        }
    }

    private sealed class Binding : IDisposable
    {
        private readonly Control owner;
        private readonly Action refresh;
        private readonly int uiThread = Environment.CurrentManagedThreadId;
        private readonly object gate = new();
        private int disposed;
        private int dirty;
        private long generation;
        private bool posted;

        public Binding(Control owner, Action refresh, bool theme, bool language)
        {
            this.owner = owner;
            this.refresh = refresh;
            owner.Disposed += OwnerDisposed;
            owner.HandleCreated += HandleCreated;
            owner.HandleDestroyed += HandleDestroyed;
            if (theme) OpsisTheme.Changed += Fire;
            if (language) OpsisStrings.LanguageChanged += Fire;
        }

        public void Fire()
        {
            if (Volatile.Read(ref disposed) != 0) return;
            Interlocked.Exchange(ref dirty, 1);
            if (Environment.CurrentManagedThreadId == uiThread)
            {
                Drain();
                return;
            }
            // InvokeRequired can be false before any handle exists. Never
            // interpret that as permission to touch a UI from this worker.
            long ticket;
            lock (gate)
            {
                if (disposed != 0 || posted || !owner.IsHandleCreated) return;
                posted = true;
                ticket = generation;
            }
            try { owner.BeginInvoke(new Action(() => Posted(ticket))); }
            catch (InvalidOperationException)
            {
                lock (gate) if (ticket == generation) posted = false;
                // Keep dirty: a subsequent notification or handle creation
                // can deliver the latest state.
            }
        }

        private void Posted(long ticket)
        {
            lock (gate)
            {
                if (ticket != generation || disposed != 0) return;
                posted = false;
            }
            Drain();
        }

        private void Drain()
        {
            if (Volatile.Read(ref disposed) != 0 || owner.IsDisposed || owner.Disposing) return;
            if (Interlocked.Exchange(ref dirty, 0) != 0) refresh();
        }

        private void HandleCreated(object? sender, EventArgs e) => Drain();

        private void HandleDestroyed(object? sender, EventArgs e)
        {
            lock (gate) { generation++; posted = false; }
        }

        private void OwnerDisposed(object? sender, EventArgs e) => Dispose();

        public void Dispose()
        {
            if (Interlocked.Exchange(ref disposed, 1) != 0) return;
            lock (gate) { generation++; posted = false; }
            Interlocked.Exchange(ref dirty, 0);
            OpsisTheme.Changed -= Fire;
            OpsisStrings.LanguageChanged -= Fire;
            owner.Disposed -= OwnerDisposed;
            owner.HandleCreated -= HandleCreated;
            owner.HandleDestroyed -= HandleDestroyed;
        }
    }
}
