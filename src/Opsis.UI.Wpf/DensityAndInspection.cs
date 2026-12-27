using System.Windows;
using System.Windows.Automation.Peers;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Opsis.UI.Wpf;

/// <summary>What UI Automation is told about one element of a WPF view (R5 R45-UI-04).</summary>
public sealed record InspectedElement(string Path, string Type, string Name, string ControlType, bool Focusable, bool Enabled);

/// <summary>Developer tool: walks the automation peers of a view. Reads only.</summary>
public static class AutomationInspector
{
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
            found.Add(new InspectedElement(item.Path, peer.GetClassName(), peer.GetName(),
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
        // WPF FontSize must be positive, finite and no greater than 35791.
        if (24 * textScale > 35791 || 18 * textScale <= 0)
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
