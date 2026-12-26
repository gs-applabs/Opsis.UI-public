using System.Windows;
using System.Windows.Automation.Peers;

namespace Opsis.UI.Wpf;

/// <summary>What UI Automation is told about one element of a WPF view (R5 R45-UI-04).</summary>
public sealed record InspectedElement(string Path, string Type, string Name, string ControlType, bool Focusable, bool Enabled);

/// <summary>Developer tool: walks the automation peers of a view. Reads only.</summary>
public static class AutomationInspector
{
    public static IReadOnlyList<InspectedElement> Inspect(UIElement root)
    {
        ArgumentNullException.ThrowIfNull(root);
        var found = new List<InspectedElement>();
        if (UIElementAutomationPeer.CreatePeerForElement(root) is { } peer) Walk(peer, peer.GetClassName(), found);
        return found;
    }

    private static void Walk(AutomationPeer peer, string path, List<InspectedElement> found)
    {
        found.Add(new InspectedElement(path, peer.GetClassName(), peer.GetName(), peer.GetAutomationControlType().ToString(),
            peer.IsKeyboardFocusable(), peer.IsEnabled()));
        var children = peer.GetChildren();
        if (children is null) return;
        for (var i = 0; i < children.Count; i++) Walk(children[i], $"{path}/{children[i].GetClassName()}[{i}]", found);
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
        owner.Resources["OpsisSpaceS"] = spaceSmall;
        owner.Resources["OpsisSpaceM"] = spaceMedium;
        owner.Resources["OpsisSpaceL"] = spaceLarge;
        owner.Resources["OpsisControlHeight"] = controlHeight;
        owner.Resources["OpsisTextScale"] = textScale;
    }

    private static void Validate(double value, string name, bool positive)
    {
        if (!double.IsFinite(value) || value < 0 || (positive && value == 0))
            throw new ArgumentOutOfRangeException(name);
    }
}
