namespace Opsis.UI;

/// <summary>What a party may do with one event type.</summary>
public enum EventCapability { Publish, Subscribe }

/// <summary>One thing that happened. <see cref="Id"/> identifies it: the same publisher and id are delivered once.</summary>
public sealed record LocalEvent<TData>(string Id, DateTimeOffset At, TData Data);

/// <summary>The name and payload type of an event, shared by both sides.</summary>
public sealed record LocalEventType<TData>(string Name);

public enum PublishResult { Delivered, Duplicate, Denied }

/// <summary>
/// Typed automation events inside one process, with a consent boundary (R5 CORE-02). Nothing is allowed until the consent callback says yes.
/// It only passes data to handlers the app registered: it starts no process, runs no script and has no privileged path. Thread safe.
/// </summary>
public sealed class LocalEventHub
{
    private readonly object gate = new();
    private readonly Func<string, EventCapability, string, bool> consent;
    private readonly HashSet<(string Party, EventCapability Capability, string Type)> granted = new();
    private readonly List<Subscription> subscriptions = new();
    private readonly LinkedList<(string Type, string Publisher, string Id, object Event)> history = new();
    private readonly HashSet<(string Publisher, string Id)> seen = new();
    private readonly int historyLimit;
    private long revocationEpoch;

    /// <param name="consent">Asked once per (party, capability, event type); the user's answer.</param>
    /// <param name="historyLimit">How many past events can be replayed and de-duplicated.</param>
    public LocalEventHub(Func<string, EventCapability, string, bool> consent, int historyLimit = 256)
    {
        this.consent = consent ?? throw new ArgumentNullException(nameof(consent));
        if (historyLimit < 1) throw new ArgumentOutOfRangeException(nameof(historyLimit));
        this.historyLimit = historyLimit;
    }

    /// <summary>Exceptions thrown by handlers; one failing handler never stops the others.</summary>
    public event Action<string, Exception>? HandlerFailed;

    private bool Allow(string party, EventCapability capability, string type)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(party);
        ArgumentException.ThrowIfNullOrWhiteSpace(type);
        var permission = (party, capability, type);
        long epoch;
        lock (gate)
        {
            if (granted.Contains(permission)) return true;
            epoch = revocationEpoch;
        }
        // Never hold the hub lock across an application consent callback.
        if (!consent(party, capability, type)) return false;
        lock (gate)
        {
            // A revocation while consent was being evaluated invalidates
            // that pending decision. A fresh request may ask again.
            if (epoch != revocationEpoch) return false;
            granted.Add(permission);
            return true;
        }
    }

    /// <summary>Takes the permission back; an existing subscription stops receiving.</summary>
    public void Revoke(string party, EventCapability capability, string type)
    {
        lock (gate)
        {
            revocationEpoch++;
            granted.Remove((party, capability, type));
            if (capability == EventCapability.Subscribe) subscriptions.RemoveAll(s => s.Party == party && s.Type == type);
        }
    }

    public PublishResult Publish<TData>(string publisher, LocalEventType<TData> type, LocalEvent<TData> happened)
    {
        ArgumentNullException.ThrowIfNull(type);
        ArgumentNullException.ThrowIfNull(happened);
        ArgumentException.ThrowIfNullOrWhiteSpace(happened.Id);
        if (!Allow(publisher, EventCapability.Publish, type.Name)) return PublishResult.Denied;
        List<Subscription> targets;
        lock (gate)
        {
            if (!granted.Contains((publisher, EventCapability.Publish, type.Name))) return PublishResult.Denied;
            if (!seen.Add((publisher, happened.Id))) return PublishResult.Duplicate;
            history.AddLast((type.Name, publisher, happened.Id, happened));
            while (history.Count > historyLimit)
            {
                var old = history.First!.Value;
                seen.Remove((old.Publisher, old.Id));
                history.RemoveFirst();
            }
            targets = subscriptions.Where(s => s.Type == type.Name).ToList();
        }
        foreach (var target in targets) Deliver(target, happened);
        return PublishResult.Delivered;
    }

    /// <summary>Returns null when consent is refused. With <paramref name="replay"/> the remembered events of this type are delivered first.</summary>
    public IDisposable? Subscribe<TData>(string subscriber, LocalEventType<TData> type, Action<LocalEvent<TData>> handler, bool replay = false)
    {
        ArgumentNullException.ThrowIfNull(type);
        ArgumentNullException.ThrowIfNull(handler);
        if (!Allow(subscriber, EventCapability.Subscribe, type.Name)) return null;
        var subscription = new Subscription(subscriber, type.Name, o => { if (o is LocalEvent<TData> e) handler(e); }, this);
        List<object> past;
        lock (gate)
        {
            if (!granted.Contains((subscriber, EventCapability.Subscribe, type.Name))) return null;
            past = replay ? history.Where(h => h.Type == type.Name).Select(h => h.Event).ToList() : new List<object>();
            subscriptions.Add(subscription);
        }
        foreach (var e in past) Deliver(subscription, e);
        return subscription;
    }

    private void Deliver(Subscription to, object happened)
    {
        // A previous callback can revoke or dispose a later target in the
        // delivery snapshot. Do not start that callback after revocation.
        // An already admitted/in-flight callback is not forcibly interrupted.
        lock (gate)
            if (!subscriptions.Contains(to) ||
                !granted.Contains((to.Party, EventCapability.Subscribe, to.Type))) return;
        try { to.Handle(happened); }
        catch (Exception ex)
        {
            // Diagnostics must not prevent delivery to other subscribers.
            if (HandlerFailed is { } observers)
                foreach (Action<string, Exception> observer in observers.GetInvocationList())
                    try { observer(to.Party, ex); }
                    catch (Exception) { /* isolate failure reporting */ }
        }
    }

    private sealed class Subscription(string party, string type, Action<object> handle, LocalEventHub hub) : IDisposable
    {
        public string Party { get; } = party;
        public string Type { get; } = type;
        public Action<object> Handle { get; } = handle;
        public void Dispose() { lock (hub.gate) hub.subscriptions.Remove(this); }
    }
}
