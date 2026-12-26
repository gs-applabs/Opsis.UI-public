using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace Opsis.UI;

/// <summary>A key chord that works only while the app's own window has focus.</summary>
public readonly record struct Shortcut(HotkeyModifiers Modifiers, int VirtualKey)
{
    public override string ToString() => HotkeyRegistrar.Format(Modifiers, VirtualKey);
}

/// <summary>One action of one app. <see cref="Id"/> is stable ("app.area.verb"); the title may change with the language.</summary>
public sealed record UiCommand(string Id, string Owner, Func<string> Title, Action Execute)
{
    public Func<bool>? CanExecute { get; init; }
    public Shortcut? DefaultShortcut { get; init; }
    public IReadOnlyList<string> Keywords { get; init; } = Array.Empty<string>();
}

public enum BindResult { Bound, UnknownCommand, NeedsModifier, Reserved, InUse }

/// <summary>
/// Shared command IDs, searchable actions and in-window shortcuts (R5 CORE-01). One registry per app, one owner per ID.
/// Nothing here is process-global: no keyboard hook, no RegisterHotKey, no availability probe. Windows and Microsoft 365 chords are refused.
/// </summary>
public sealed class CommandRegistry
{
    private static readonly Regex IdShape = new(@"^[a-z0-9]+(\.[a-z0-9_-]+)+\z", RegexOptions.CultureInvariant);
    private readonly Dictionary<string, UiCommand> commands = new(StringComparer.Ordinal);
    private readonly Dictionary<string, Shortcut?> overrides = new(StringComparer.Ordinal);

    public IReadOnlyCollection<UiCommand> All => commands.Values;

    public void Register(UiCommand command)
    {
        ArgumentNullException.ThrowIfNull(command);
        if (!IdShape.IsMatch(command.Id)) throw new ArgumentException($"Command id '{command.Id}' must look like 'app.area.verb'.", nameof(command));
        if (string.IsNullOrWhiteSpace(command.Owner)) throw new ArgumentException("A command needs an owner.", nameof(command));
        if (commands.TryGetValue(command.Id, out var other)) throw new InvalidOperationException($"'{command.Id}' is already owned by {other.Owner}.");
        if (command.DefaultShortcut is { } s && Check(command.Id, s) is var r and not BindResult.Bound)
            throw new InvalidOperationException($"Default shortcut {s} of '{command.Id}' is refused: {r}.");
        // Defaults must also be unique when saved overrides are cleared.
        if (command.DefaultShortcut is { } defaultKey &&
            commands.Values.Any(existing => existing.DefaultShortcut == defaultKey))
            throw new InvalidOperationException($"Default shortcut {defaultKey} is already assigned.");
        commands.Add(command.Id, command);
    }

    public Shortcut? ShortcutOf(string id)
    {
        if (overrides.TryGetValue(id, out var chosen)) return chosen;
        return commands.TryGetValue(id, out var c) ? c.DefaultShortcut : null;
    }

    /// <summary>Gives the command the user's chord; null removes its shortcut.</summary>
    public BindResult Bind(string id, Shortcut? shortcut)
    {
        if (!commands.ContainsKey(id)) return BindResult.UnknownCommand;
        if (shortcut is { } s && Check(id, s) is var r and not BindResult.Bound) return r;
        overrides[id] = shortcut;
        return BindResult.Bound;
    }

    private BindResult Check(string id, Shortcut s)
    {
        var validity = CheckChord(s);
        if (validity != BindResult.Bound) return validity;
        return commands.Keys.Any(other => other != id && ShortcutOf(other) == s) ? BindResult.InUse : BindResult.Bound;
    }

    private static BindResult CheckChord(Shortcut s)
    {
        if (((int)s.Modifiers & ~15) != 0 || s.VirtualKey is < 1 or > 254)
            return BindResult.Reserved;
        var functionKey = s.VirtualKey is >= 0x70 and <= 0x87;
        if ((s.Modifiers & (HotkeyModifiers.Ctrl | HotkeyModifiers.Alt)) == 0 && !functionKey) return BindResult.NeedsModifier;
        if (s.Modifiers.HasFlag(HotkeyModifiers.Win) || ReservedHotkeys.Check(s.Modifiers, s.VirtualKey) is not null) return BindResult.Reserved;
        return BindResult.Bound;
    }

    /// <summary>The user's changes only, for the app's settings file. An empty text means "no shortcut".</summary>
    public Dictionary<string, string> ExportOverrides() => overrides.ToDictionary(o => o.Key,
        o => o.Value is { } s ? $"{(int)s.Modifiers}:{s.VirtualKey}" : "", StringComparer.Ordinal);

    /// <summary>Applies saved changes. Entries that are unknown, damaged or now refused are skipped and returned.</summary>
    public IReadOnlyList<string> ImportOverrides(IReadOnlyDictionary<string, string> saved)
    {
        ArgumentNullException.ThrowIfNull(saved);
        var skipped = new SortedSet<string>(StringComparer.Ordinal);
        var proposed = new Dictionary<string, Shortcut?>(StringComparer.Ordinal);
        foreach (var (id, text) in saved)
        {
            if (!commands.ContainsKey(id) || text is null) { skipped.Add(id); continue; }
            if (text.Length == 0) { proposed[id] = null; continue; }
            var parts = text.Split(':');
            if (parts.Length != 2 || !int.TryParse(parts[0], out var m) || !int.TryParse(parts[1], out var vk))
            { skipped.Add(id); continue; }
            var chord = new Shortcut((HotkeyModifiers)m, vk);
            if (CheckChord(chord) != BindResult.Bound) { skipped.Add(id); continue; }
            proposed[id] = chord;
        }

        // Resolve the complete proposed assignment, not individual imports.
        // This permits swaps and cycles. Conflicting proposed entries fall
        // back to their defaults; recheck because that can expose a conflict.
        while (true)
        {
            var collisions = commands.Values
                .Select(c => (c.Id, Chord: proposed.TryGetValue(c.Id, out var s) ? s : c.DefaultShortcut))
                .Where(x => x.Chord.HasValue).GroupBy(x => x.Chord)
                .Where(g => g.Count() > 1).SelectMany(g => g)
                .Select(x => x.Id).Where(proposed.ContainsKey).Distinct().ToArray();
            if (collisions.Length == 0) break;
            foreach (var id in collisions)
            {
                proposed.Remove(id);
                skipped.Add(id);
            }
        }

        overrides.Clear();
        foreach (var pair in proposed) overrides.Add(pair.Key, pair.Value);
        return skipped.ToArray();
    }

    /// <summary>Commands matching every word of <paramref name="query"/> in title, keywords or id; accents and case are ignored (Greek too).</summary>
    public IReadOnlyList<UiCommand> Search(string? query, int limit = 50)
    {
        var words = Fold(query ?? "").Split(' ', StringSplitOptions.RemoveEmptyEntries);
        var found = new List<(int Rank, string Title, UiCommand Command)>();
        foreach (var c in commands.Values)
        {
            var title = Fold(c.Title());
            var all = title + " " + Fold(string.Join(' ', c.Keywords)) + " " + c.Id;
            if (!words.All(w => all.Contains(w, StringComparison.Ordinal))) continue;
            var rank = words.Length == 0 ? 2 : title.StartsWith(words[0], StringComparison.Ordinal) ? 0 : title.Contains(words[0], StringComparison.Ordinal) ? 1 : 2;
            found.Add((rank, title, c));
        }
        return found.OrderBy(f => f.Rank).ThenBy(f => f.Title, StringComparer.Ordinal).Take(Math.Max(0, limit)).Select(f => f.Command).ToList();
    }

    private static string Fold(string text)
    {
        var b = new StringBuilder(text.Length);
        foreach (var ch in text.Normalize(NormalizationForm.FormD))
            if (CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.NonSpacingMark) b.Append(char.ToLowerInvariant(ch));
        return b.ToString().Replace('ς', 'σ');
    }

    public bool TryExecute(string id)
    {
        if (!commands.TryGetValue(id, out var c) || c.CanExecute?.Invoke() == false) return false;
        c.Execute();
        return true;
    }

    public bool TryHandle(HotkeyModifiers modifiers, int virtualKey)
    {
        var chord = new Shortcut(modifiers, virtualKey);
        var id = commands.Keys.FirstOrDefault(k => ShortcutOf(k) == chord);
        return id is not null && TryExecute(id);
    }

    /// <summary>Listens to the keys of this window only. Dispose to stop.</summary>
    public IDisposable Attach(Form window)
    {
        ArgumentNullException.ThrowIfNull(window);
        window.KeyPreview = true;
        KeyEventHandler handler = (_, e) =>
        {
            var m = (e.Control ? HotkeyModifiers.Ctrl : 0) | (e.Alt ? HotkeyModifiers.Alt : 0) | (e.Shift ? HotkeyModifiers.Shift : 0);
            if (TryHandle(m, (int)e.KeyCode)) e.Handled = e.SuppressKeyPress = true;
        };
        window.KeyDown += handler;
        return new Detach(() => window.KeyDown -= handler);
    }

    private sealed class Detach(Action action) : IDisposable
    {
        private Action? undo = action;
        public void Dispose() { undo?.Invoke(); undo = null; }
    }
}
