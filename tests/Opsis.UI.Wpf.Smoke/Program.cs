using System.Diagnostics;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using Opsis.UI.Wpf;

internal static class Program
{
    [STAThread]
    public static void Main()
    {
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        VerifyScopes();
        VerifyToggleAlignment();
        VisualAudit.Run();
        ResourceAudit();
        app.Shutdown();
    }
    private static void VerifyScopes()
    {
        var a = new Border();
        var b = new Border();
        var retained = new ResourceDictionary();
        a.Resources.MergedDictionaries.Add(retained);
        using var first = new ThemeScope(a);
        using var second = new ThemeScope(b, "light");
        var other = b.FindResource("OpsisBackgroundBrush");
        var before = a.Resources;
        var replacement = new ResourceDictionary();
        a.Resources = replacement;
        first.Apply("forest");
        if (before.MergedDictionaries.Count != 1 || replacement.MergedDictionaries.Count != 1)
            throw new Exception("Scope migration failed.");
        replacement.MergedDictionaries.Clear();
        first.Apply("dawn");
        if (replacement.MergedDictionaries.Count != 1 || !ReferenceEquals(other, b.FindResource("OpsisBackgroundBrush")))
            throw new Exception("Scope repair or isolation failed.");
        var original = a.FindResource("OpsisBackgroundBrush");
        try { first.Apply("invalid"); throw new InvalidOperationException("Invalid palette accepted."); }
        catch (ArgumentException) { }
        if (!ReferenceEquals(original, a.FindResource("OpsisBackgroundBrush"))) throw new Exception("Invalid palette altered resources.");
        first.Dispose();
        first.Dispose();
        if (replacement.MergedDictionaries.Count != 0 || b.Resources.MergedDictionaries.Count != 1)
            throw new Exception("Scope disposal failed.");
        Console.WriteLine("Scope isolation and repair: PASS");
    }
    private static void VerifyToggleAlignment()
    {
        var host = new Border();
        using var scope = new ThemeScope(host);
        var toggle = new ToggleButton
        {
            Content = "_Toggle",
            Style = (Style)host.FindResource("OpsisWpfToggle"),
            HorizontalContentAlignment = HorizontalAlignment.Right,
            VerticalContentAlignment = VerticalAlignment.Bottom
        };
        host.Child = toggle;
        foreach (var theme in new[]{"dark","light","signatureglass","contrast"})
        {
            scope.Apply(theme);
            host.Measure(new Size(400, 100));
            host.Arrange(new Rect(0, 0, 400, 100));
            host.UpdateLayout();
            toggle.ApplyTemplate();
            if (toggle.Template.FindName("ToggleContent",toggle) is not ContentPresenter label ||
                label.HorizontalAlignment != HorizontalAlignment.Right ||
                label.VerticalAlignment != VerticalAlignment.Bottom || !label.RecognizesAccessKey)
                throw new Exception("Toggle content alignment or access key contract failed.");
        }
        Console.WriteLine("Toggle alignment and access keys: PASS");
    }
    private static void ResourceAudit()
    {
        var host = new Border();
        using var scope = new ThemeScope(host);
        var list = new ListBox { ItemsSource = Enumerable.Range(1,10000), Height = 200, Style = (Style)host.FindResource("OpsisWpfListBox") };
        host.Child = list;
        void Cycle(int count)
        {
            for (int i = 0; i < count; i++)
            {
                scope.Apply(i % 2 == 0 ? "dark" : "light");
                host.Measure(new Size(400,220));
                host.Arrange(new Rect(0,0,400,220));
                host.UpdateLayout();
                if (host.Resources.MergedDictionaries.Count != 1 || list.Items.Count != 10000 ||
                    VirtualizingPanel.GetVirtualizationMode(list) != VirtualizationMode.Recycling)
                    throw new Exception("Resource accumulation or virtualization contract failed.");
            }
        }
        void Collect() { GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect(); }
        Cycle(20); Collect();
        using var proc = Process.GetCurrentProcess();
        proc.Refresh();
        var initial = new { managed = GC.GetTotalMemory(false), privateBytes = proc.PrivateMemorySize64, handles = proc.HandleCount };
        var cpu = proc.TotalProcessorTime;
        var sw = Stopwatch.StartNew();
        Cycle(200); Collect();
        sw.Stop(); proc.Refresh();
        var final = new { managed = GC.GetTotalMemory(false), privateBytes = proc.PrivateMemorySize64, handles = proc.HandleCount };
        var output = Environment.GetEnvironmentVariable("OPSIS_WPF_VISUAL_DIR") ?? Path.GetTempPath();
        Directory.CreateDirectory(output);
        File.WriteAllText(Path.Combine(output,"resource-audit.json"), System.Text.Json.JsonSerializer.Serialize(new {
            cycles = 200, initial, final, elapsedMs = sw.ElapsedMilliseconds, cpuMs = (proc.TotalProcessorTime-cpu).TotalMilliseconds,
            scope = "Offscreen theme churn; not idle or installer performance"
        }));
        if (final.managed - initial.managed > 32L * 1024 * 1024 || final.handles - initial.handles > 64)
            throw new Exception("Theme churn exceeded managed memory or handle growth budget.");
        Console.WriteLine("Resource churn: PASS");
    }
}
