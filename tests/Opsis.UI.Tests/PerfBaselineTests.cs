using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;
using Xunit;

namespace Opsis.UI.Tests;

/// <summary>R5 CORE-05: measured numbers, only when asked for (set OPSIS_PERF to the output file). No thresholds, no invented values.</summary>
[Collection("ui")]
public class PerfBaselineTests
{
    [DllImport("user32.dll")] private static extern uint GetGuiResources(IntPtr process, uint flags);

    [Fact]
    public void WriteBaselineWhenAsked() => Sta.Run(() =>
    {
        var output = Environment.GetEnvironmentVariable("OPSIS_PERF");
        if (string.IsNullOrWhiteSpace(output)) return;
        var me = Process.GetCurrentProcess();
        var results = new SortedDictionary<string, double>(StringComparer.Ordinal);

        double Time(Action a) { var w = Stopwatch.StartNew(); a(); return Math.Round(w.Elapsed.TotalMilliseconds, 1); }
        void Window(int controls)
        {
            using var form = new Form { ShowInTaskbar = false, StartPosition = FormStartPosition.Manual, Location = new Point(-32000, -32000), Size = new Size(900, 700) };
            var panel = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoScroll = true };
            panel.SuspendLayout();
            for (var i = 0; i < controls; i++)
                panel.Controls.Add((i % 4) switch { 0 => new FlatButton { Text = "Button" }, 1 => new FlatToggle { Text = "Switch" }, 2 => new FlatSlider(), _ => new FlatCheckBox { Text = "Check" } });
            panel.ResumeLayout();
            form.Controls.Add(panel);
            form.Show();
            Application.DoEvents();
        }

        results["firstWindow_40controls_ms"] = Time(() => Window(40));
        results["secondWindow_40controls_ms"] = Time(() => Window(40));
        results["window_1000controls_ms"] = Time(() => Window(1000));

        GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect();
        var gdi = GetGuiResources(me.Handle, 0); var user = GetGuiResources(me.Handle, 1); me.Refresh(); var handles = me.HandleCount;
        for (var i = 0; i < 100; i++) Window(40);
        GC.Collect(); GC.WaitForPendingFinalizers(); Application.DoEvents(); GC.Collect(); me.Refresh();
        results["after100windows_gdiHandles_delta"] = (long)GetGuiResources(me.Handle, 0) - gdi;
        results["after100windows_userHandles_delta"] = (long)GetGuiResources(me.Handle, 1) - user;
        results["after100windows_kernelHandles_delta"] = me.HandleCount - handles;
        results["workingSet_MB"] = Math.Round(me.WorkingSet64 / 1048576.0, 1);

        var items = Enumerable.Range(0, 100_000).Select(i => "row " + i).ToArray();
        using (var list = new FlatList { Size = new Size(300, 400) })
        using (var host = Sta.Host(list))
        {
            results["list_100000rows_load_ms"] = Time(() => { list.SetItems(items); Application.DoEvents(); });
            results["list_100000rows_paint_ms"] = Time(() => { list.SelectedIndex = 99_999; using var b = Sta.Render(list); });
        }

        using (var idle = new Form { ShowInTaskbar = false, StartPosition = FormStartPosition.Manual, Location = new Point(-32000, -32000) })
        {
            idle.Controls.Add(new FlatProgress { Dock = DockStyle.Top });
            idle.Show();
            me.Refresh(); var cpu = me.TotalProcessorTime; var w = Stopwatch.StartNew();
            while (w.ElapsedMilliseconds < 5000) { Application.DoEvents(); Thread.Sleep(15); }
            me.Refresh();
            results["idle5s_processCpu_percentOfOneCore"] = Math.Round((me.TotalProcessorTime - cpu).TotalMilliseconds / w.ElapsedMilliseconds * 100, 1);
        }

        File.WriteAllText(output, JsonSerializer.Serialize(new
        {
            measuredUtc = DateTime.UtcNow.ToString("yyyy-MM-dd"), os = RuntimeInformation.OSDescription, runtime = RuntimeInformation.FrameworkDescription,
            logicalProcessors = Environment.ProcessorCount, configuration = "test host, windows off-screen",
            notMeasured = new[] { "GPU", "cold process start of a real app", "multi-hour soak" }, results
        }, new JsonSerializerOptions { WriteIndented = true }));
    });
}
