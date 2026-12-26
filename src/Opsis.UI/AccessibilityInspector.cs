using System.Text.Json;
using System.Text.Json.Serialization;

namespace Opsis.UI;

/// <summary>What an assistive technology is told about one control, and how readable its text is.</summary>
public sealed record InspectedControl(string Path, string Type, string? Name, string Role, string? Value, string State, bool Focusable,
    string? Foreground, string? Background, double? Contrast, IReadOnlyList<string> Issues);

/// <summary>One theme's text contrast, against the WCAG 4.5:1 line.</summary>
public sealed record ThemeContrast(string Theme, string Pair, double Ratio, bool Readable);

/// <summary>
/// Developer tool (R5 R45-UI-04): reads the semantic state of a live WinForms tree and exports it with contrast diagnostics.
/// It reports; it changes nothing. Contrast uses the control's own colours, so gradients, glass and images still need eyes.
/// </summary>
public static class AccessibilityInspector
{
    public const double ReadableRatio = 4.5;

    public static IReadOnlyList<InspectedControl> Inspect(Control root)
    {
        ArgumentNullException.ThrowIfNull(root);
        var found = new List<InspectedControl>();
        Walk(root, root.GetType().Name, found);
        return found;
    }

    private static void Walk(Control control, string path, List<InspectedControl> found)
    {
        var a = control.AccessibilityObject;
        var state = a.State;
        var protectedValue = (state & AccessibleStates.Protected) != 0 ||
            control is TextBox box && (box.UseSystemPasswordChar || box.PasswordChar != '\0');
        var focusable = control.TabStop && control.CanSelect;
        // A protected editor must not expose its text through the diagnostic
        // export, even if a custom accessibility peer exposes an unsafe value
        // or derives its name from the editor text. Keep explicit field labels.
        var candidateName = protectedValue ? control.AccessibleName : a.Name;
        var name = string.IsNullOrWhiteSpace(candidateName) ? null : candidateName;
        var issues = new List<string>();
        if (focusable && name is null) issues.Add("no-name");
        string? fore = null, back = null;
        double? ratio = null;
        if (control is not Form && (protectedValue || !string.IsNullOrWhiteSpace(control.Text)))
        {
            var background = Behind(control);
            fore = Hex(control.ForeColor);
            back = Hex(background);
            var measured = Contrast.Ratio(control.ForeColor, background);
            ratio = Math.Round(measured, 2);
            if (control.Enabled && measured < ReadableRatio) issues.Add("low-contrast");
        }
        found.Add(new InspectedControl(path, control.GetType().Name, name, a.Role.ToString(),
            protectedValue ? null : a.Value, state.ToString(), focusable, fore, back, ratio, issues));
        for (var i = 0; i < control.Controls.Count; i++)
        {
            var child = control.Controls[i];
            Walk(child, $"{path}/{child.GetType().Name}[{i}]", found);
        }
    }

    private static Color Behind(Control control)
    {
        for (Control? c = control; c is not null; c = c.Parent)
            if (c.BackColor.A == 255) return c.BackColor;
        return SystemColors.Control;
    }

    private static string Hex(Color c) => $"#{c.R:X2}{c.G:X2}{c.B:X2}";

    /// <summary>Text, muted text and accent of every shipped theme on its background and surface.</summary>
    public static IReadOnlyList<ThemeContrast> InspectThemes()
    {
        var themes = new[] { ("Dark", OpsisPalette.Dark), ("Light", OpsisPalette.Light) }
            .Concat(OpsisThemes.Named.Select(n => (n, OpsisThemes.TryGet(n)!)));
        var rows = new List<ThemeContrast>();
        foreach (var (name, t) in themes)
            foreach (var (pair, fore, back) in new[] { ("text/background", t.Text, t.Background), ("text/surface", t.Text, t.Surface),
                         ("muted/background", t.TextMuted, t.Background), ("muted/surface", t.TextMuted, t.Surface), ("accent/background", t.Accent, t.Background) })
            {
                var measured = Contrast.Ratio(fore, back);
                rows.Add(new ThemeContrast(name, pair, Math.Round(measured, 2), measured >= ReadableRatio));
            }
        return rows;
    }

    private static readonly JsonSerializerOptions Json = new() { WriteIndented = true, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull };

    /// <summary>The report as JSON; identical input gives identical text.</summary>
    public static string Export(Control root) => JsonSerializer.Serialize(new { Schema = 1, Controls = Inspect(root), Themes = InspectThemes() }, Json);
}
