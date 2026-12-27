namespace Opsis.UI;

/// <summary>
/// Common Windows presentation adapter. Use the existing application NotifyIcon,
/// on its owning UI thread. The host retains its one click/close handler and supplies
/// application identity via that icon. No additional tray icon or second popup.
/// </summary>
public static class WindowsBalloon
{
    public static bool TryShow(NotifyIcon? icon, NotificationMessage message)
    {
        ArgumentNullException.ThrowIfNull(message);
        if (icon is null || !icon.Visible) return false;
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
        icon.ShowBalloonTip(8000, BoundText(message.Title, 63), BoundText(message.Body, 255), kind);
        return true;
    }

    internal static string BoundText(string text, int limit)
    {
        if (text.Length <= limit) return text;
        int length = limit - 1;
        if (length > 0 && char.IsHighSurrogate(text[length - 1])) length--;
        return text[..length] + "…";
    }
}
