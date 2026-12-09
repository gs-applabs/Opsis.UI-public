using System.Windows;
using System.Windows.Media;

namespace Opsis.UI.Wpf;

/// <summary>Opt-in resources for a single window or view; no global theme mutation or subscriptions.
/// Existing UI6 exported palettes remain the canonical source. Call Apply on the owning dispatcher.</summary>
public sealed class ThemeScope : IDisposable
{
    private readonly FrameworkElement _owner;
    private readonly ResourceDictionary _scope = new();
    private readonly ResourceDictionary _controls = new() { Source = new Uri("/Opsis.UI.Wpf;component/Themes/Controls.xaml", UriKind.Relative) };
    private static readonly string[] Names = ["dark","light","midnight","forest","dawn","contrast","heritage-dark","heritage-light","signatureglass"];
    private bool _disposed;
    private ResourceDictionary? _palette;
    private ResourceDictionary? _attachedResources;
    public ThemeScope(FrameworkElement owner,string theme="dark")
    {
        ArgumentNullException.ThrowIfNull(owner);
        _owner=owner;
        Apply(theme);
    }
    public void Apply(string theme)
    {
        _owner.Dispatcher.VerifyAccess();
        ObjectDisposedException.ThrowIf(_disposed,this);
        if(!Names.Contains(theme,StringComparer.Ordinal))throw new ArgumentException("Unknown Opsis palette.",nameof(theme));
        var palette=new ResourceDictionary { Source=new Uri("/Opsis.UI.Wpf;component/Themes/opsis-ui6-"+theme+".xaml",UriKind.Relative) };
        if(SystemParameters.HighContrast)
        {
            palette["OpsisBackgroundBrush"]=SystemColors.WindowBrush;
            palette["OpsisSurfaceBrush"]=SystemColors.WindowBrush;
            palette["OpsisBorderBrush"]=SystemColors.WindowTextBrush;
            palette["OpsisTextBrush"]=SystemColors.WindowTextBrush;
            palette["OpsisTextMutedBrush"]=SystemColors.WindowTextBrush;
            palette["OpsisAccentBrush"]=SystemColors.HighlightBrush;
            palette["OpsisOnAccentBrush"]=SystemColors.HighlightTextBrush;
            palette["OpsisReadableMutedBrush"]=SystemColors.WindowTextBrush;
            palette["OpsisFocusBrush"]=SystemColors.WindowTextBrush;
        }
        else
        {
            var accent=((SolidColorBrush)palette["OpsisAccentBrush"]).Color;
            double Linear(byte c){double v=c/255.0;return v<=0.04045?v/12.92:Math.Pow((v+0.055)/1.055,2.4);}
            double lum=0.2126*Linear(accent.R)+0.7152*Linear(accent.G)+0.0722*Linear(accent.B);
            palette["OpsisOnAccentBrush"]=lum>0.179?Brushes.Black:Brushes.White;
        }
        if(_palette is null)
        {
            _scope.MergedDictionaries.Add(palette);
            _scope.MergedDictionaries.Add(_controls);
        }
        else _scope.MergedDictionaries[0]=palette;
        _palette=palette;

        var resources = _owner.Resources;
        if (!ReferenceEquals(resources, _attachedResources))
        {
            _attachedResources?.MergedDictionaries.Remove(_scope);
            resources.MergedDictionaries.Add(_scope);
            _attachedResources = resources;
        }
        else if (!resources.MergedDictionaries.Contains(_scope))
        {
            // Hosts may clear their existing resource dictionary without replacing it.
            resources.MergedDictionaries.Add(_scope);
        }
    }
    public void Dispose()
    {
        _owner.Dispatcher.VerifyAccess();
        if(_disposed)return;
        _disposed=true;
        _attachedResources?.MergedDictionaries.Remove(_scope);
        _attachedResources = null;
        _scope.MergedDictionaries.Clear();
        _palette=null;
    }
}
