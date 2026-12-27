namespace Opsis.UI;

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
        // Shell limits are UTF-16 code units, but the visible prefix must end
        // at a complete Unicode text element (combining marks, emoji ZWJ
        // sequences and regional-indicator pairs included).
        int budget = limit - 1;
        int length = 0;
        while (length < budget)
        {
            int elementLength = System.Globalization.StringInfo.GetNextTextElementLength(text.AsSpan(length));
            if (elementLength > budget - length) break;
            length += elementLength;
        }
        return text[..length] + "…";
    }
}
