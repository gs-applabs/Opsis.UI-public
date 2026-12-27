namespace Opsis.UI;

/// <summary>Exactly one presentation channel for a notification.</summary>
public enum NotificationChannel { Custom, WindowsBalloon }

public enum NotificationSeverity { Information, Warning, Error }

/// <summary>Accepted means submitted to the selected presenter, not observed on screen.</summary>
public enum NotificationResult { Accepted, Duplicate, Unavailable }

/// <summary>
/// Stable event identity supplied by the owning application. The same identity is used
/// for both channels; title/body are display text, never an identity or executable action.
/// </summary>
public sealed record NotificationMessage(string EventId, string Title, string Body,
    NotificationSeverity Severity = NotificationSeverity.Information);

/// <summary>
/// Shared exclusive-channel admission and bounded in-process deduplication.
/// Create one instance per application. Hosts retain persistent version/event history,
/// user consent, OS quiet-hours policy, click routing and their existing tray icon.
/// No background workers, timers, implicit fallback or external services.
/// </summary>
public sealed class NotificationRouter
{
    private readonly object gate = new();
    private readonly int historyLimit;
    private readonly HashSet<string> pending = new(StringComparer.Ordinal);
    private readonly HashSet<string> accepted = new(StringComparer.Ordinal);
    private readonly Queue<string> order = new();

    public NotificationRouter(int historyLimit = 256)
    {
        if (historyLimit < 1 || historyLimit > 4096) throw new ArgumentOutOfRangeException(nameof(historyLimit));
        this.historyLimit = historyLimit;
    }

    /// <summary>
    /// Invoke on the owning presentation thread. Refused or failed presentation
    /// does not consume an event identity. Changing channel does not resend a
    /// previously accepted event. The presenter runs outside the admission lock.
    /// </summary>
    public NotificationResult Present(NotificationMessage message, NotificationChannel channel,
        Func<NotificationMessage, bool> custom, Func<NotificationMessage, bool> windows)
    {
        ArgumentNullException.ThrowIfNull(message);
        ArgumentNullException.ThrowIfNull(custom);
        ArgumentNullException.ThrowIfNull(windows);
        if (string.IsNullOrWhiteSpace(message.EventId) || message.EventId.Length > 512 ||
            string.IsNullOrWhiteSpace(message.Title) || string.IsNullOrWhiteSpace(message.Body))
            throw new ArgumentException("A notification requires a stable event identity, title and body.", nameof(message));
        if (!Enum.IsDefined(message.Severity))
            throw new ArgumentOutOfRangeException(nameof(message), "Invalid severity.");
        var presenter = channel switch
        {
            NotificationChannel.Custom => custom,
            NotificationChannel.WindowsBalloon => windows,
            _ => throw new ArgumentOutOfRangeException(nameof(channel))
        };

        lock (gate)
        {
            if (accepted.Contains(message.EventId)) return NotificationResult.Duplicate;
            // An in-flight presentation has not been accepted yet. A host
            // must not persist a seen marker on the strength of this result.
            if (pending.Contains(message.EventId)) return NotificationResult.Unavailable;
            // Do not admit unbounded concurrent presentations.
            if (pending.Count >= historyLimit) return NotificationResult.Unavailable;
            pending.Add(message.EventId);
        }

        bool submitted = false;
        try
        {
            submitted = presenter(message);
            return submitted ? NotificationResult.Accepted : NotificationResult.Unavailable;
        }
        finally
        {
            lock (gate)
            {
                pending.Remove(message.EventId);
                if (submitted)
                {
                    accepted.Add(message.EventId);
                    order.Enqueue(message.EventId);
                    while (order.Count > historyLimit) accepted.Remove(order.Dequeue());
                }
            }
        }
    }
}

/// <summary>
/// Common Windows presentation adapter. Use the existing application NotifyIcon,
/// on its owning UI thread. The host retains its one click/close handler and supplies
/// application identity via that icon. No additional tray icon or second popup.
/// </summary>
public static class WindowsBalloon
{
    public static bool TryShow(NotifyIcon? icon, NotificationMessage message) => TryShow(icon, message, 8000);

    /// <summary>Preserves the host's requested duration; Windows controls actual display.</summary>
    public static bool TryShow(NotifyIcon? icon, NotificationMessage message, int timeoutMilliseconds)
    {
        ArgumentNullException.ThrowIfNull(message);
        if (timeoutMilliseconds < 0) throw new ArgumentOutOfRangeException(nameof(timeoutMilliseconds));
        if (icon is null || !icon.Visible || icon.Icon is null) return false;
        if (string.IsNullOrWhiteSpace(message.Title) || string.IsNullOrWhiteSpace(message.Body))
            throw new ArgumentException("A title and body are required.", nameof(message));
        var kind = message.Severity switch
        {
            NotificationSeverity.Information => ToolTipIcon.Info,
            NotificationSeverity.Warning => ToolTipIcon.Warning,
            NotificationSeverity.Error => ToolTipIcon.Error,
            _ => throw new ArgumentOutOfRangeException(nameof(message))
        };
        // Windows ultimately controls timing, presentation and suppression.
        icon.ShowBalloonTip(timeoutMilliseconds, BoundText(message.Title, 63), BoundText(message.Body, 255), kind);
        return true;
    }

    internal static string BoundText(string text, int limit)
    {
        ArgumentNullException.ThrowIfNull(text);
        if (limit < 1) throw new ArgumentOutOfRangeException(nameof(limit));
        if (text.Length <= limit) return text;
        int length = limit - 1;
        if (length > 0 && char.IsHighSurrogate(text[length - 1])) length--;
        return text[..length] + "…";
    }
}
