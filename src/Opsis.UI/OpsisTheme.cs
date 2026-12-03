namespace Opsis.UI;

/// <summary>The colour tokens every control of the library reads. An app implements this (or uses <see cref="OpsisPalette"/>) and hands it to <see cref="OpsisTheme.Use"/>.</summary>
public interface IOpsisTheme
{
    bool IsDark { get; }
    /// <summary>The window / page colour.</summary>
    Color Background { get; }
    /// <summary>Cards, inputs, buttons.</summary>
    Color Surface { get; }
    Color Border { get; }
    Color Text { get; }
    Color TextMuted { get; }
    Color Accent { get; }

    /// <summary>Hover colour of buttons, rows and the open combo box. Optional: the default is the surface moved a little towards the text colour.</summary>
    Color SurfaceHover => FlatDraw.Blend(Surface, Text, IsDark ? 0.10 : 0.07);

    /// <summary>Text and tick colour on top of <see cref="Accent"/>. Optional: white by default; a host with a light accent returns a dark colour.</summary>
    Color OnAccent => Color.White;
}

/// <summary>A fixed set of tokens. <see cref="Dark"/> and <see cref="Light"/> are the Opsis defaults.</summary>
public sealed record OpsisPalette(bool IsDark, Color Background, Color Surface, Color Border, Color Text, Color TextMuted, Color Accent) : IOpsisTheme
{
    public static OpsisPalette Dark { get; } = new(true, Color.FromArgb(24, 24, 28), Color.FromArgb(36, 36, 42), Color.FromArgb(62, 62, 72),
        Color.FromArgb(235, 235, 240), Color.FromArgb(160, 160, 172), Color.FromArgb(0, 188, 212));

    public static OpsisPalette Light { get; } = new(false, Color.FromArgb(243, 243, 247), Color.FromArgb(255, 255, 255), Color.FromArgb(214, 214, 222),
        Color.FromArgb(28, 28, 32), Color.FromArgb(96, 96, 108), Color.FromArgb(0, 188, 212));
}

/// <summary>The theme the controls draw with. Read at paint time, so a theme object whose properties change (a live adapter) is followed without any call.</summary>
public static class OpsisTheme
{
    /// <summary>Raised by <see cref="Use"/> and <see cref="NotifyChanged"/>; controls that cache nothing simply repaint.</summary>
    public static event Action? Changed;

    public static IOpsisTheme Current { get; private set; } = OpsisPalette.Dark;

    public static void Use(IOpsisTheme theme)
    {
        Current = theme ?? throw new ArgumentNullException(nameof(theme));
        Changed?.Invoke();
    }

    /// <summary>For live adapters: tell the controls that the tokens behind <see cref="Current"/> changed.</summary>
    public static void NotifyChanged() => Changed?.Invoke();
}
