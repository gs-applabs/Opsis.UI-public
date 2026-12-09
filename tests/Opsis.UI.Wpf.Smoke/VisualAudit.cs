using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Automation.Provider;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Opsis.UI.Wpf;

internal static class VisualAudit
{
    private static readonly string[] Themes = ["dark", "light", "midnight", "forest", "dawn", "contrast", "heritage-dark", "heritage-light", "signatureglass"];
    private static readonly int[] Dpis = [96,120,144,168,192];

    internal static void Run()
    {
        string output = Environment.GetEnvironmentVariable("OPSIS_WPF_VISUAL_DIR") ?? Path.Combine(Path.GetTempPath(), "opsis-wpf-visual");
        Directory.CreateDirectory(output);
        const int width = 720, height = 640;
        var host = new Border { UseLayoutRounding = true, SnapsToDevicePixels = true, Padding = new Thickness(20) };
        host.SetResourceReference(Border.BackgroundProperty, "OpsisBackgroundBrush");
        using var scope = new ThemeScope(host);
        var panel = new StackPanel();
        host.Child = panel;
        T Add<T>(T control, string key) where T : FrameworkElement
        {
            control.Style = (Style)host.FindResource(key);
            control.Margin = new Thickness(0, 0, 0, 8);
            panel.Children.Add(control);
            return control;
        }
        Add(new TextBlock { Text = "Opsis.UI.Wpf 0.6.1 | Ελληνικά / English", FontSize = 21 }, "OpsisWpfTextBlock");
        Add(new TextBlock { Text = "Secondary text — readable across themes" }, "OpsisWpfMutedText");
        var button = Add(new Button { Content = "_Apply" }, "OpsisWpfPrimaryButton");
        AutomationProperties.SetName(button, "Apply");
        var text = Add(new TextBox { Text = "Editable text" }, "OpsisWpfTextBox");
        AutomationProperties.SetName(text, "Editable text");
        var toggle = Add(new ToggleButton { Content = "_Enabled", IsChecked = true }, "OpsisWpfToggle");
        AutomationProperties.SetName(toggle, "Enabled");
        var combo = Add(new ComboBox { ItemsSource = new[] { "First", "Second" }, SelectedIndex = 1 }, "OpsisWpfComboBox");
        AutomationProperties.SetName(combo, "Theme choice");
        var slider = Add(new Slider { Minimum = 0, Maximum = 100, Value = 42 }, "OpsisWpfSlider");
        AutomationProperties.SetName(slider, "Range");
        Add(new ProgressBar { Value = 70, Height = 14 }, "OpsisWpfProgressBar");
        Add(new CheckBox { Content = "_Remember", IsChecked = true }, "OpsisWpfCheckBox");
        Add(new ListBox { ItemsSource = new[] { "One", "Two" }, SelectedIndex = 0, Height = 85 }, "OpsisWpfListBox");
        var tabs = Add(new TabControl { Height = 85 }, "OpsisWpfTabControl");
        var firstTab = new TabItem { Header = "_First", Content = "First panel", Style = (Style)host.FindResource("OpsisWpfTabItem") };
        var secondTab = new TabItem { Header = "_Second", Content = "Second panel", Style = (Style)host.FindResource("OpsisWpfTabItem") };
        tabs.Items.Add(firstTab); tabs.Items.Add(secondTab); tabs.SelectedIndex = 1;
        var sliderPeer = new SliderAutomationPeer(slider);
        if (sliderPeer.GetName() != "Range" || sliderPeer.GetPattern(PatternInterface.RangeValue) is not IRangeValueProvider range)
            throw new Exception("Slider automation unavailable.");
        range.SetValue(64);
        var togglePeer = new ToggleButtonAutomationPeer(toggle);
        if (togglePeer.GetName() != "Enabled" || togglePeer.GetPattern(PatternInterface.Toggle) is not IToggleProvider toggleProvider)
            throw new Exception("Toggle automation unavailable.");
        toggleProvider.Toggle(); toggleProvider.Toggle();
        if (new ButtonAutomationPeer(button).GetPattern(PatternInterface.Invoke) is not IInvokeProvider)
            throw new Exception("Button automation unavailable.");
        int captures = 0;
        foreach (var theme in Themes)
        {
            scope.Apply(theme);
            Color Get(string key) => ((SolidColorBrush)host.FindResource(key)).Color;
            var bg = Get("OpsisBackgroundBrush");
            var surface = Get("OpsisSurfaceBrush");
            var fg = Get("OpsisTextBrush");
            var muted = Get("OpsisReadableMutedBrush");
            var focus = Get("OpsisFocusBrush");
            if (!SystemParameters.HighContrast)
            {
                if (Math.Min(Ratio(fg,bg),Ratio(fg,surface)) < 4.5 ||
                    Math.Min(Ratio(muted,bg),Ratio(muted,surface)) < 4.5 ||
                    Math.Min(Ratio(focus,bg),Ratio(focus,surface)) < 3 ||
                    Ratio(Get("OpsisOnAccentBrush"),Get("OpsisAccentBrush")) < 4.5)
                    throw new Exception("Insufficient contrast: " + theme);
            }
            host.Measure(new Size(width,height));
            host.Arrange(new Rect(0,0,width,height));
            host.UpdateLayout();
            secondTab.ApplyTemplate();
            if (secondTab.Template.FindName("SelectedMarker",secondTab) is not Border marker || marker.Visibility != Visibility.Visible)
                throw new Exception("Selected tab indicator missing: " + theme);
            if (tabs.SelectedIndex != 1 || panel.DesiredSize.Height > height - 40 || slider.Value != 64 || toggle.IsChecked != true ||
                text.Text != "Editable text" || combo.SelectedIndex != 1)
                throw new Exception("Layout overflow or lost control state: " + theme);
            foreach (int dpi in Dpis)
            {
                int pw = width * dpi / 96, ph = height * dpi / 96;
                var bitmap = new RenderTargetBitmap(pw, ph, dpi, dpi, PixelFormats.Pbgra32);
                bitmap.Render(host);
                int stride = pw * 4;
                byte[] pixels = new byte[stride * ph];
                bitmap.CopyPixels(pixels, stride, 0);
                int sample = BitConverter.ToInt32(pixels, 0);
                bool nonblank = false;
                for (int i = 4; i < pixels.Length; i += 4)
                    if (BitConverter.ToInt32(pixels, i) != sample) { nonblank = true; break; }
                if (!nonblank || bitmap.PixelWidth != pw || bitmap.PixelHeight != ph)
                    throw new Exception("Blank or incorrectly sized capture.");
                var png = new PngBitmapEncoder();
                png.Frames.Add(BitmapFrame.Create(bitmap));
                using var stream = File.Create(Path.Combine(output, $"{theme}-{dpi}.png"));
                png.Save(stream);
                captures++;
            }
        }
        if (captures != Themes.Length * Dpis.Length) throw new Exception("Incomplete visual audit.");
        Console.WriteLine($"Visual audit: {captures} render captures and contrast/automation PASS");
    }
    private static double Ratio(Color a, Color b)
    {
        static double L(Color c)
        {
            static double Linear(byte v) { double s = v / 255.0; return s <= .04045 ? s / 12.92 : Math.Pow((s+.055)/1.055,2.4); }
            return .2126*Linear(c.R)+.7152*Linear(c.G)+.0722*Linear(c.B);
        }
        return (Math.Max(L(a),L(b))+.05)/(Math.Min(L(a),L(b))+.05);
    }
}
