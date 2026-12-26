namespace Opsis.UI;

/// <summary>How tight the interface is.</summary>
public enum UiDensity { Compact, Comfort, Reading }

/// <summary>Beginner hides what <see cref="AdvancedSection"/> holds; Pro opens it.</summary>
public enum LayoutMode { Beginner, Pro }

/// <summary>
/// The user's density and reading-text choice (R5 CORE-04 / R45-UI-01). Derived from <see cref="OpsisTokens"/>: no second token system.
/// Text scale is independent of density and of Windows DPI scaling. Persist with <see cref="SettingsStore{T}"/>.
/// </summary>
public sealed class DensityPreference
{
    public const float MinTextScale = 0.85f, MaxTextScale = 2f;

    public UiDensity Density { get; set; } = UiDensity.Comfort;
    public float TextScale { get; set; } = 1f;

    private UiDensity Valid => Enum.IsDefined(Density) ? Density : UiDensity.Comfort;

    private float Text => float.IsFinite(TextScale) ? Math.Clamp(TextScale, MinTextScale, MaxTextScale) : 1f;

    private float SpaceFactor => Valid switch { UiDensity.Compact => 0.75f, UiDensity.Reading => 1.25f, _ => 1f };

    /// <summary>A spacing value of the token scale at this density.</summary>
    public int Space(int token) => Math.Max(1, (int)Math.Round(token * SpaceFactor));

    public float Font(float tokenPoints) => tokenPoints * Text;

    /// <summary>Never smaller than the text needs, never below a 24 px pointer target.</summary>
    public int ControlHeight => Math.Max(24, (int)Math.Ceiling(Math.Max(OpsisTokens.ControlHeight * (Valid == UiDensity.Compact ? 0.875f : Valid == UiDensity.Reading ? 1.125f : 1f),
        OpsisTokens.ControlHeight * Text)));

    /// <summary>The values as CSS custom properties, for web hosts.</summary>
    public string ToCss() => FormattableString.Invariant(
        $":root{{--opsis-space-s:{Space(OpsisTokens.SpaceS)}px;--opsis-space-m:{Space(OpsisTokens.SpaceM)}px;--opsis-space-l:{Space(OpsisTokens.SpaceL)}px;--opsis-control-height:{ControlHeight}px;--opsis-text-scale:{Text}}}");
}

/// <summary>One panel as the user left it. Sizes are logical (96 dpi) pixels.</summary>
public sealed class PanelState
{
    public bool Visible { get; set; } = true;
    public int Size { get; set; }
    public DockStyle Dock { get; set; }
}

/// <summary>
/// Saved panels and docking (R5 CORE-04), keyed by <see cref="Control.Name"/>: split positions, docked size, side and visibility.
/// Persist with <see cref="SettingsStore{T}"/>. A panel that no longer exists is ignored; a saved size never pushes content off the window.
/// </summary>
public sealed class LayoutProfile
{
    public LayoutMode Mode { get; set; } = LayoutMode.Beginner;
    public Dictionary<string, PanelState> Panels { get; set; } = new(StringComparer.Ordinal);

    public void Capture(params Control[] panels)
    {
        ArgumentNullException.ThrowIfNull(panels);
        var next = new Dictionary<string, PanelState>(StringComparer.Ordinal);
        // Validate and capture the entire batch before changing the profile.
        // Names are stable identities, so ambiguous names cannot overwrite one another.
        foreach (var p in panels)
        {
            if (p is null || p.IsDisposed || string.IsNullOrWhiteSpace(p.Name))
                throw new ArgumentException("A saved panel needs a live control and a Name.", nameof(panels));
            if (next.ContainsKey(p.Name))
                throw new ArgumentException("Saved panel names must be unique.", nameof(panels));
            var size = p is SplitContainer s ? s.SplitterDistance : p.Dock is DockStyle.Left or DockStyle.Right ? p.Width : p.Height;
            var previouslyVisible = Panels is null || !Panels.TryGetValue(p.Name, out var old) || old is null || old.Visible;
            next.Add(p.Name, new PanelState
            {
                // Control.Visible is false for everything on a window that is not shown, so keep what was set.
                Visible = p.Parent is null || p.Parent.Visible ? p.Visible : previouslyVisible,
                Size = (int)Math.Round(size * 96f / Math.Max(1, p.DeviceDpi)),
                Dock = p.Dock,
            });
        }
        Panels ??= new Dictionary<string, PanelState>(StringComparer.Ordinal);
        foreach (var pair in next) Panels[pair.Key] = pair.Value;
    }

    public void Restore(params Control[] panels)
    {
        ArgumentNullException.ThrowIfNull(panels);
        if (Panels is null) return;
        foreach (var p in panels)
        {
            if (p is null || p.IsDisposed || string.IsNullOrWhiteSpace(p.Name) ||
                !Panels.TryGetValue(p.Name, out var state) || state is null) continue;
            var size = (int)Math.Round(Math.Clamp(state.Size, 0, 10000) * p.DeviceDpi / 96f);
            if (p is SplitContainer split)
            {
                var room = (split.Orientation == Orientation.Vertical ? split.Width : split.Height) - split.SplitterWidth - split.Panel2MinSize;
                if (size > 0 && room >= split.Panel1MinSize) split.SplitterDistance = Math.Clamp(size, split.Panel1MinSize, room);
            }
            else
            {
                if (state.Dock is DockStyle.Left or DockStyle.Right or DockStyle.Top or DockStyle.Bottom) p.Dock = state.Dock;
                var horizontal = p.Dock is DockStyle.Left or DockStyle.Right;
                if (p.Parent is { } parent) size = Math.Min(size, horizontal ? parent.ClientSize.Width : parent.ClientSize.Height);
                // Fill and undocked controls are sized by their host. A
                // persisted edge-panel dimension must never resize them.
                if (size > 0 && p.Dock is DockStyle.Left or DockStyle.Right or DockStyle.Top or DockStyle.Bottom)
                {
                    if (horizontal) p.Width = size;
                    else p.Height = size;
                }
            }
            p.Visible = state.Visible;
        }
    }
}
