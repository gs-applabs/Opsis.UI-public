using System.Text.Json;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Opsis.UI.Wpf;

/// <summary>What UI Automation is told about one element of a WPF view (R5 R45-UI-04).</summary>
public sealed record InspectedElement(string Path, string Type, string Name, string ControlType, bool Focusable, bool Enabled);

/// <summary>Developer tool: walks the automation peers of a view. Reads only.</summary>
public static class AutomationInspector
{
    /// <summary>Contrast of an actual scoped resource pair. Null denotes a missing,
    /// translucent or non-solid brush; that pair needs visual inspection.</summary>
    public sealed record ScopedContrast(string Pair, double? Ratio, double Required, bool? Readable);

    public static IReadOnlyList<ScopedContrast> InspectContrast(FrameworkElement root)
    {
        ArgumentNullException.ThrowIfNull(root);
        root.Dispatcher.VerifyAccess();
        (string Pair, string Fore, string Back, double Required)[] pairs =
        [
            ("text/background", "OpsisTextBrush", "OpsisBackgroundBrush", 4.5),
            ("text/surface", "OpsisTextBrush", "OpsisSurfaceBrush", 4.5),
            ("muted/background", "OpsisReadableMutedBrush", "OpsisBackgroundBrush", 4.5),
            ("muted/surface", "OpsisReadableMutedBrush", "OpsisSurfaceBrush", 4.5),
            ("focus/background", "OpsisFocusBrush", "OpsisBackgroundBrush", 3),
            ("focus/surface", "OpsisFocusBrush", "OpsisSurfaceBrush", 3),
            ("on-accent/accent", "OpsisOnAccentBrush", "OpsisAccentBrush", 4.5)
        ];
        static double? Luminance(object? resource)
        {
            if (resource is not SolidColorBrush brush || brush.Opacity != 1 || brush.Color.A != 255)
                return null;
            static double Linear(byte channel)
            {
                double value = channel / 255.0;
                return value <= 0.04045 ? value / 12.92 : Math.Pow((value + 0.055) / 1.055, 2.4);
            }
            Color color = brush.Color;
            return 0.2126 * Linear(color.R) + 0.7152 * Linear(color.G) + 0.0722 * Linear(color.B);
        }
        var result = new List<ScopedContrast>(pairs.Length);
        foreach (var pair in pairs)
        {
            double? a = Luminance(root.TryFindResource(pair.Fore)), b = Luminance(root.TryFindResource(pair.Back));
            double? ratio = a.HasValue && b.HasValue
                ? (Math.Max(a.Value, b.Value) + 0.05) / (Math.Min(a.Value, b.Value) + 0.05) : null;
            result.Add(new ScopedContrast(pair.Pair, ratio.HasValue ? Math.Round(ratio.Value, 2) : null,
                pair.Required, ratio.HasValue ? ratio.Value >= pair.Required : null));
        }
        return result;
    }

    /// <summary>Opt-in local developer export; no file, network or global theme
    /// mutation. Palette contrast is not a measurement of rendered glass or images.</summary>
    public static string Export(UIElement root)
    {
        var elements = Inspect(root);
        return JsonSerializer.Serialize(new
        {
            Schema = 1,
            Controls = elements,
            MissingNames = elements.Where(e => e.Focusable && string.IsNullOrWhiteSpace(e.Name)).Select(e => e.Path),
            Contrast = root is FrameworkElement owner ? InspectContrast(owner) : Array.Empty<ScopedContrast>()
        }, new JsonSerializerOptions { WriteIndented = true });
    }

    public static IReadOnlyList<InspectedElement> Inspect(UIElement root)
    {
        ArgumentNullException.ThrowIfNull(root);
        root.Dispatcher.VerifyAccess();
        var found = new List<InspectedElement>();
        var seen = new HashSet<AutomationPeer>(ReferenceEqualityComparer.Instance);
        // Layout containers such as Border and StackPanel may have no peer.
        // Discover the first peer on each visual branch, then follow its actual
        // automation children rather than reporting template visuals as controls.
        var visuals = new Stack<(DependencyObject Element, string Path)>();
        visuals.Push((root, ""));
        while (visuals.TryPop(out var item))
        {
            if (item.Element is UIElement element &&
                UIElementAutomationPeer.CreatePeerForElement(element) is { } peer)
            {
                Walk(peer, item.Path + peer.GetClassName(), found, seen);
                continue;
            }

            var path = item.Path + item.Element.GetType().Name;
            if (item.Element is not (Visual or Visual3D)) continue;
            for (var i = VisualTreeHelper.GetChildrenCount(item.Element) - 1; i >= 0; i--)
                visuals.Push((VisualTreeHelper.GetChild(item.Element, i), $"{path}[{i}]/"));
        }
        return found;
    }

    private static void Walk(AutomationPeer root, string path, List<InspectedElement> found,
        HashSet<AutomationPeer> seen)
    {
        // Explicit stack avoids recursive overflow and repeated custom peers.
        // Reverse insertion preserves the original depth-first sibling order.
        var pending = new Stack<(AutomationPeer Peer, string Path)>();
        pending.Push((root, path));
        while (pending.TryPop(out var item))
        {
            var peer = item.Peer;
            if (!seen.Add(peer)) continue;
            // Never ask a protected peer to derive its name from editor data.
            // The explicit UI Automation label remains available.
            string name = peer.IsPassword()
                ? peer is UIElementAutomationPeer elementPeer ? AutomationProperties.GetName(elementPeer.Owner) : string.Empty
                : peer.GetName();
            found.Add(new InspectedElement(item.Path, peer.GetClassName(), name,
                peer.GetAutomationControlType().ToString(), peer.IsKeyboardFocusable(), peer.IsEnabled()));
            var children = peer.GetChildren();
            if (children is null) continue;
            for (var i = children.Count - 1; i >= 0; i--)
                pending.Push((children[i], $"{item.Path}/{children[i].GetClassName()}[{i}]"));
        }
    }
}

/// <summary>Density and reading-text scale for WPF views, with the same numbers as the WinForms side (R5 CORE-04).</summary>
public static class ScopeDensity
{
    /// <summary>Publishes OpsisSpaceS/M/L, OpsisControlHeight and OpsisTextScale into the element's resources.
    /// The values come from the app's DensityPreference; this package has no second token table.</summary>
    public static void Apply(FrameworkElement owner, double spaceSmall, double spaceMedium, double spaceLarge, double controlHeight, double textScale)
    {
        ArgumentNullException.ThrowIfNull(owner);
        owner.Dispatcher.VerifyAccess();
        // Validate all inputs before publishing any resource. Invalid values
        // must never reach WPF layout dependency properties.
        Validate(spaceSmall, nameof(spaceSmall), false);
        Validate(spaceMedium, nameof(spaceMedium), false);
        Validate(spaceLarge, nameof(spaceLarge), false);
        Validate(controlHeight, nameof(controlHeight), true);
        Validate(textScale, nameof(textScale), true);
        // Ask the framework itself; do not assume future WPF font limits.
        if (!System.Windows.Controls.TextBlock.FontSizeProperty.IsValidValue(24 * textScale) ||
            !System.Windows.Controls.TextBlock.FontSizeProperty.IsValidValue(18 * textScale))
            throw new ArgumentOutOfRangeException(nameof(textScale));
        owner.Resources["OpsisSpaceS"] = spaceSmall;
        owner.Resources["OpsisSpaceM"] = spaceMedium;
        owner.Resources["OpsisSpaceL"] = spaceLarge;
        owner.Resources["OpsisControlHeight"] = controlHeight;
        owner.Resources["OpsisTextScale"] = textScale;
        // All interactive role heights follow the explicitly selected density.
        // Without Apply, the styles retain their historical per-role defaults.
        owner.Resources["OpsisNavigationHeight"] = controlHeight;
        owner.Resources["OpsisChoiceHeight"] = controlHeight;
        owner.Resources["OpsisListRowHeight"] = controlHeight;
        owner.Resources["OpsisTabHeight"] = controlHeight;
        owner.Resources["OpsisSliderHeight"] = controlHeight;
        owner.Resources["OpsisPageHeadingSize"] = 24 * textScale;
        owner.Resources["OpsisSectionHeadingSize"] = 18 * textScale;
    }

    private static void Validate(double value, string name, bool positive)
    {
        if (!double.IsFinite(value) || value < 0 || (positive && value == 0))
            throw new ArgumentOutOfRangeException(name);
    }
}
