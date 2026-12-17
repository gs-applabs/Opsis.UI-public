using System.ComponentModel;
using System.Runtime.InteropServices;

namespace Opsis.UI;

/// <summary>Modifier flags; the values are the Win32 <c>MOD_*</c> values, so they can be passed straight to RegisterHotKey.</summary>
[Flags]
public enum HotkeyModifiers { None = 0, Alt = 1, Ctrl = 2, Shift = 4, Win = 8 }

/// <summary>A known OS or application shortcut. Hard identifies a reserved chord; both hard and soft conflicts are refused in keyboard compatibility mode.</summary>
public sealed record HotkeyConflict(string Name, bool Hard);

/// <summary>
/// The list of shortcuts reserved by Windows, shared by every Opsis app (plan 0B.2): ask <see cref="Check"/> BEFORE registering a global shortcut.
/// Toolkit independent (plain flags + virtual-key codes). The list is add-only.
/// </summary>
public static class ReservedHotkeys
{
    private const int Tab = 0x09, Esc = 0x1B, Space = 0x20, Delete = 0x2E, F4 = 0x73, PrintScreen = 0x2C;
    private const int Left = 0x25, Up = 0x26, Right = 0x27, Down = 0x28;

    private static readonly Dictionary<(HotkeyModifiers, int), HotkeyConflict> Table = Build();

    private static Dictionary<(HotkeyModifiers, int), HotkeyConflict> Build()
    {
        var t = new Dictionary<(HotkeyModifiers, int), HotkeyConflict>();
        void Hard(HotkeyModifiers m, int vk, string name) => t[(m, vk)] = new HotkeyConflict(name, true);
        void Soft(HotkeyModifiers m, int vk, string name) => t[(m, vk)] = new HotkeyConflict(name, false);

        foreach (var c in "ADEFGHIKLMNOPQRSTUVWXYZ") Hard(HotkeyModifiers.Win, c, "Windows+" + c);
        for (var d = 0; d <= 9; d++) Hard(HotkeyModifiers.Win, '0' + d, "Windows+" + d);
        foreach (var (vk, n) in new[] { (Left, "Left"), (Right, "Right"), (Up, "Up"), (Down, "Down") })
        {
            Hard(HotkeyModifiers.Win, vk, "Windows+" + n);
            Hard(HotkeyModifiers.Win | HotkeyModifiers.Shift, vk, "Windows+Shift+" + n);
        }
        Hard(HotkeyModifiers.Win, Tab, "Windows+Tab");
        Hard(HotkeyModifiers.Win, Space, "Windows+Space");
        Hard(HotkeyModifiers.Win, PrintScreen, "Windows+PrintScreen");
        Hard(HotkeyModifiers.Win | HotkeyModifiers.Shift, 'S', "Windows+Shift+S");
        Hard(HotkeyModifiers.Win | HotkeyModifiers.Ctrl, 'D', "Windows+Ctrl+D");
        Hard(HotkeyModifiers.Win | HotkeyModifiers.Ctrl, F4, "Windows+Ctrl+F4");
        Hard(HotkeyModifiers.Win | HotkeyModifiers.Ctrl, Left, "Windows+Ctrl+Left");
        Hard(HotkeyModifiers.Win | HotkeyModifiers.Ctrl, Right, "Windows+Ctrl+Right");
        Hard(HotkeyModifiers.Alt, Tab, "Alt+Tab");
        Hard(HotkeyModifiers.Alt | HotkeyModifiers.Shift, Tab, "Alt+Shift+Tab");
        Hard(HotkeyModifiers.Alt, F4, "Alt+F4");
        Hard(HotkeyModifiers.Alt, Esc, "Alt+Esc");
        Hard(HotkeyModifiers.Alt, Space, "Alt+Space");
        Hard(HotkeyModifiers.Ctrl, Esc, "Ctrl+Esc");
        Hard(HotkeyModifiers.Ctrl | HotkeyModifiers.Shift, Esc, "Ctrl+Shift+Esc");
        Hard(HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, Delete, "Ctrl+Alt+Delete");
        Hard(HotkeyModifiers.Alt, PrintScreen, "Alt+PrintScreen");

        foreach (var c in "ACVXYZ") Soft(HotkeyModifiers.Ctrl, c, "Ctrl+" + c);
        Soft(HotkeyModifiers.Ctrl, 'S', "Ctrl+S");
        foreach (var (vk, n) in new[] { (Left, "Left"), (Right, "Right"), (Up, "Up"), (Down, "Down") })
            Soft(HotkeyModifiers.Ctrl | HotkeyModifiers.Shift, vk, "Ctrl+Shift+" + n + " (text selection)");
        // Microsoft 365 uses these even when RegisterHotKey would otherwise succeed.
        Soft(HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, 'M', "Word: insert comment");
        Soft(HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, 'F', "Word: insert footnote");
        Soft(HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, 'D', "Word: insert endnote");
        Soft(HotkeyModifiers.Ctrl, 0xC0, "Excel: show formulas (layout dependent)");
        Hard(HotkeyModifiers.None, 0x7B, "F12 (debugger reserved)");
        return t;
    }

    /// <summary>Known conflict, or null when the table has no entry. Null never certifies global availability.</summary>
    public static HotkeyConflict? Check(HotkeyModifiers modifiers, int virtualKey)
    {
        if (Table.TryGetValue((modifiers, virtualKey), out var c)) return c;
        if ((modifiers & HotkeyModifiers.Win) != 0) return new HotkeyConflict("Windows logo key reserved", true);
        if (virtualKey == 0x7B) return new HotkeyConflict("F12 (debugger reserved)", true);
        return null;
    }

    /// <summary>All reserved shortcuts (for the docs and the tests).</summary>
    public static IReadOnlyCollection<HotkeyConflict> All => Table.Values;
}

public enum HotkeyStatus { Registered, ReservedByWindows, TakenByOtherApp, DisabledByCompatibility }

/// <summary>The outcome of one registration. Compatibility mode also refuses unknown chords; no native claim is attempted.</summary>
public sealed record HotkeyResult(HotkeyStatus Status, string Combo, string? ConflictName, int Win32Error, string? Warning = null)
{
    public bool Ok => Status == HotkeyStatus.Registered;
}

/// <summary>
/// Registers a global shortcut with the reserved-list check and a real answer: refused by the list, refused by Windows (already taken), or done.
/// The caller shows <see cref="Message"/> to the user (notification) instead of failing silently.
/// </summary>
public static class HotkeyRegistrar
{
    // One shared source owner. Do not infer safety from a successful Win32 registration:
    // Office and other foreground applications normally use unregistered local accelerators.
    public static bool GlobalKeyboardEnabled => false;
    /// <summary>For tests: replaces the Win32 call (hwnd, id, modifiers, vk) -> (ok, error).</summary>
    public static Func<IntPtr, int, uint, uint, (bool Ok, int Error)>? Native { get; set; }

    public static HotkeyResult TryRegister(IntPtr hwnd, int id, HotkeyModifiers modifiers, int virtualKey)
    {
        var combo = Format(modifiers, virtualKey);
        var conflict = ReservedHotkeys.Check(modifiers, virtualKey);
        if (conflict is { Hard: true }) return new HotkeyResult(HotkeyStatus.ReservedByWindows, combo, conflict.Name, 0);
        if (!GlobalKeyboardEnabled || conflict != null)
            return new HotkeyResult(HotkeyStatus.DisabledByCompatibility, combo, conflict?.Name, 0);

        var (ok, error) = Native is { } native ? native(hwnd, id, (uint)modifiers, (uint)virtualKey) : Call(hwnd, id, (uint)modifiers, (uint)virtualKey);
        if (!ok) return new HotkeyResult(HotkeyStatus.TakenByOtherApp, combo, null, error);
        return new HotkeyResult(HotkeyStatus.Registered, combo, conflict?.Name, 0, conflict?.Name);
    }

    public static bool Unregister(IntPtr hwnd, int id) => UnregisterHotKey(hwnd, id);

    /// <summary>"Ctrl+Alt+G", "Win+Shift+S", "Ctrl+Alt+Left".</summary>
    public static string Format(HotkeyModifiers modifiers, int virtualKey)
    {
        var parts = new List<string>();
        if (modifiers.HasFlag(HotkeyModifiers.Win)) parts.Add("Win");
        if (modifiers.HasFlag(HotkeyModifiers.Ctrl)) parts.Add("Ctrl");
        if (modifiers.HasFlag(HotkeyModifiers.Alt)) parts.Add("Alt");
        if (modifiers.HasFlag(HotkeyModifiers.Shift)) parts.Add("Shift");
        parts.Add(((Keys)virtualKey).ToString());
        return string.Join("+", parts);
    }

    /// <summary>One user-facing text for all the failed registrations (translated), or "" when none failed.</summary>
    public static string Message(IEnumerable<HotkeyResult> results)
    {
        var failed = results.Where(r => !r.Ok).ToList();
        if (failed.Count == 0) return "";
        var reserved = string.Join(", ", failed.Where(r => r.Status == HotkeyStatus.ReservedByWindows).Select(r => r.Combo));
        var taken = string.Join(", ", failed.Where(r => r.Status == HotkeyStatus.TakenByOtherApp).Select(r => r.Combo));
        var lines = new List<string>();
        if (reserved.Length > 0) lines.Add(OpsisStrings.T("ui.hotkey.reserved", reserved));
        if (taken.Length > 0) lines.Add(OpsisStrings.T("ui.hotkey.taken", taken));
        var disabled = string.Join(", ", failed.Where(r => r.Status == HotkeyStatus.DisabledByCompatibility).Select(r => r.Combo));
        if (disabled.Length > 0) lines.Add("Windows / Microsoft 365 — global shortcuts disabled: " + disabled);
        return string.Join(" ", lines);
    }

    private static (bool, int) Call(IntPtr hwnd, int id, uint mods, uint vk)
    {
        var ok = RegisterHotKey(hwnd, id, mods, vk);
        return (ok, ok ? 0 : new Win32Exception(Marshal.GetLastWin32Error()).NativeErrorCode);
    }

    [DllImport("user32.dll", SetLastError = true)] private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);
    [DllImport("user32.dll")] private static extern bool UnregisterHotKey(IntPtr hWnd, int id);
}
