using System.Diagnostics;
using System.Text.Json.Nodes;
using Xunit;

namespace Opsis.UI.Tests;

// 0.4.0 additions: reserved hotkeys + registrar, settings store, restart mechanism, status bar, live binding, combo drop-down dispose.
[Collection("strings")]
public sealed class SharedTests
{
    private sealed class Cfg { public string Name { get; set; } = "x"; public int Size { get; set; } = 3; public string? Theme { get; set; } }

    private static string TempFile() => Path.Combine(Path.GetTempPath(), "opsisui-" + Guid.NewGuid().ToString("N"), "settings.json");

    // ---- hotkeys
    [Theory]
    [InlineData(HotkeyModifiers.Win, 'D')]
    [InlineData(HotkeyModifiers.Win, 'L')]
    [InlineData(HotkeyModifiers.Win, 'E')]
    [InlineData(HotkeyModifiers.Win, 'R')]
    [InlineData(HotkeyModifiers.Win, 0x09)]
    [InlineData(HotkeyModifiers.Alt, 0x09)]
    [InlineData(HotkeyModifiers.Win, 0x25)]
    [InlineData(HotkeyModifiers.Win | HotkeyModifiers.Shift, 'S')]
    [InlineData(HotkeyModifiers.Ctrl | HotkeyModifiers.Shift, 0x1B)]
    public void WindowsDefaultsAreReserved(HotkeyModifiers m, int vk)
    {
        var c = ReservedHotkeys.Check(m, vk);
        Assert.NotNull(c);
        Assert.True(c!.Hard);
    }

    [Fact]
    public void OpsisOwnShortcutsAreNotReserved()
    {
        Assert.Null(ReservedHotkeys.Check(HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, 'G'));
        Assert.Null(ReservedHotkeys.Check(HotkeyModifiers.Ctrl | HotkeyModifiers.Alt | HotkeyModifiers.Shift, 0x25));
        Assert.Null(ReservedHotkeys.Check(HotkeyModifiers.Ctrl, 0xC0));
    }

    [Fact]
    public void CtrlShiftArrowIsASoftConflict()
    {
        var c = ReservedHotkeys.Check(HotkeyModifiers.Ctrl | HotkeyModifiers.Shift, 0x25);
        Assert.NotNull(c);
        Assert.False(c!.Hard);
    }

    [Fact]
    public void RegistrarRefusesReservedWithoutCallingWindows()
    {
        var called = false;
        HotkeyRegistrar.Native = (_, _, _, _) => { called = true; return (true, 0); };
        try
        {
            var r = HotkeyRegistrar.TryRegister(IntPtr.Zero, 1, HotkeyModifiers.Win, 'D');
            Assert.Equal(HotkeyStatus.ReservedByWindows, r.Status);
            Assert.False(called);
            Assert.Equal("Win+D", r.Combo);
        }
        finally { HotkeyRegistrar.Native = null; }
    }

    [Fact]
    public void RegistrarReportsTakenAndOk()
    {
        try
        {
            HotkeyRegistrar.Native = (_, _, _, _) => (false, 1409);
            var taken = HotkeyRegistrar.TryRegister(IntPtr.Zero, 1, HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, 'G');
            Assert.Equal(HotkeyStatus.TakenByOtherApp, taken.Status);
            Assert.Equal(1409, taken.Win32Error);
            Assert.Equal("Ctrl+Alt+G", taken.Combo);

            HotkeyRegistrar.Native = (_, _, _, _) => (true, 0);
            Assert.True(HotkeyRegistrar.TryRegister(IntPtr.Zero, 2, HotkeyModifiers.Ctrl | HotkeyModifiers.Alt, 'M').Ok);
            var soft = HotkeyRegistrar.TryRegister(IntPtr.Zero, 3, HotkeyModifiers.Ctrl | HotkeyModifiers.Shift, 0x27);
            Assert.True(soft.Ok);
            Assert.NotNull(soft.Warning);
        }
        finally { HotkeyRegistrar.Native = null; }
    }

    [Fact]
    public void MessageNamesEveryFailedShortcut()
    {
        var list = new[]
        {
            new HotkeyResult(HotkeyStatus.Registered, "Ctrl+Alt+M", null, 0),
            new HotkeyResult(HotkeyStatus.TakenByOtherApp, "Ctrl+Alt+G", null, 1409),
            new HotkeyResult(HotkeyStatus.ReservedByWindows, "Win+D", "Windows+D", 0)
        };
        var text = HotkeyRegistrar.Message(list);
        Assert.Contains("Ctrl+Alt+G", text);
        Assert.Contains("Win+D", text);
        Assert.DoesNotContain("Ctrl+Alt+M", text);
        Assert.Equal("", HotkeyRegistrar.Message(list.Take(1)));
    }

    // ---- settings store
    [Fact]
    public void StoreRoundTripsWithSchemaVersion()
    {
        var path = TempFile();
        var store = new SettingsStore<Cfg>(path, 2);
        Assert.Equal(3, store.Load().Size);
        Assert.True(store.Save(new Cfg { Name = "a", Size = 9 }));
        var node = JsonNode.Parse(File.ReadAllText(path))!.AsObject();
        Assert.Equal(2, (int)node["schemaVersion"]!);
        Assert.Equal(9, store.Load().Size);
        Assert.False(File.Exists(path + ".tmp"));
    }

    [Fact]
    public void StoreMigratesStepByStepAndRewritesTheFile()
    {
        var path = TempFile();
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllText(path, "{\"oldName\":\"legacy\",\"Size\":5}"); // no schemaVersion = version 0
        var store = new SettingsStore<Cfg>(path, 2)
            .AddMigration(0, n => { n["Name"] = n["oldName"]?.DeepClone(); n.Remove("oldName"); })
            .AddMigration(1, n => n["Theme"] = "Midnight");
        var c = store.Load();
        Assert.Equal("legacy", c.Name);
        Assert.Equal(5, c.Size);
        Assert.Equal("Midnight", c.Theme);
        Assert.Equal(2, (int)JsonNode.Parse(File.ReadAllText(path))!["schemaVersion"]!);
    }

    [Fact]
    public void StoreQuarantinesADamagedFileAndKeepsBackup()
    {
        var path = TempFile();
        var store = new SettingsStore<Cfg>(path);
        store.Save(new Cfg { Size = 1 });
        store.Save(new Cfg { Size = 2 });
        Assert.True(File.Exists(path + ".bak"));
        File.WriteAllText(path, "{ not json");
        Assert.Equal(3, store.Load().Size);
        Assert.True(File.Exists(path + ".corrupt"));
        Assert.False(File.Exists(path));
    }

    // ---- restart
    [Fact]
    public void RestartCollectsReasonsOnceAndLaunchesThenExits()
    {
        RestartCoordinator.Clear();
        RestartCoordinator.Require("Language");
        RestartCoordinator.Require("Language");
        RestartCoordinator.Require("Tray");
        Assert.Equal(2, RestartCoordinator.Pending.Count);

        ProcessStartInfo? started = null;
        var exited = false;
        RestartCoordinator.Launcher = p => started = p;
        try
        {
            Assert.True(RestartCoordinator.Restart(() => exited = true, "--minimized"));
        }
        finally { RestartCoordinator.Launcher = null; }
        Assert.True(exited);
        Assert.False(RestartCoordinator.HasPending);
        Assert.Equal("cmd.exe", started!.FileName);
        Assert.Contains("--minimized", started.Arguments);
        Assert.DoesNotContain("powershell", started.Arguments, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void PromptRestartsOnlyOnYesAndOnlyWhenPending()
    {
        RestartCoordinator.Clear();
        RestartPrompt.Answer = _ => true;
        RestartCoordinator.Launcher = _ => { };
        try
        {
            Assert.False(RestartPrompt.AskIfPending(null, () => { })); // nothing pending: no dialog, no restart
            RestartCoordinator.Require("x");
            RestartPrompt.Answer = _ => false;
            Assert.False(RestartPrompt.AskIfPending(null, () => { }));
            Assert.True(RestartCoordinator.HasPending); // "Later" keeps it
            RestartPrompt.Answer = _ => true;
            var exited = false;
            Assert.True(RestartPrompt.AskIfPending(null, () => exited = true));
            Assert.True(exited);
        }
        finally { RestartPrompt.Answer = null; RestartCoordinator.Launcher = null; RestartCoordinator.Clear(); }
    }

    // ---- status bar (behaviour of the 2.4.6.x status label: permanent text + transient message that falls back)
    [Fact]
    public void StatusBarMessageFallsBackToPermanentText() => Sta.Run(() =>
    {
        using var bar = new OpsisStatusBar();
        bar.Status = "CPU 3%";
        Assert.Equal("CPU 3%", bar.CurrentText);
        bar.ShowMessage("Saved", StatusSeverity.Success, 0);
        Assert.Equal("Saved", bar.CurrentText);
        Assert.Equal(StatusSeverity.Success, bar.CurrentSeverity);
        bar.ClearMessage();
        Assert.Equal("CPU 3%", bar.CurrentText);
        bar.SetSegment("ram", "RAM 40%");
        bar.SetSegment("ver", "v1");
        bar.SetSegment("ram", "RAM 41%");
        Assert.Equal(new[] { "ram", "ver" }, bar.Segments.Select(s => s.Key));
        bar.SetSegment("ram", null);
        Assert.Single(bar.Segments);
        using var bmp = new Bitmap(300, 26);
        bar.Size = new Size(300, 26);
        bar.DrawToBitmap(bmp, new Rectangle(0, 0, 300, 26)); // paints without throwing
    });

    [Fact]
    public void StatusBarUnsubscribesFromThemeWhenDisposed() => Sta.Run(() =>
    {
        var bar = new OpsisStatusBar();
        bar.Dispose();
        OpsisTheme.NotifyChanged(); // must not touch the disposed bar
    });

    // ---- live binding
    [Fact]
    public void LiveBindingRunsOnThemeAndLanguageChangeAndStopsAfterDispose() => Sta.Run(() =>
    {
        var count = 0;
        var panel = new Panel();
        OpsisLive.Bind(panel, () => count++);
        Assert.Equal(1, count);
        OpsisTheme.NotifyChanged();
        Assert.Equal(2, count);
        var old = OpsisStrings.Language;
        OpsisStrings.Language = old == "de" ? "fr" : "de";
        Assert.Equal(3, count);
        OpsisStrings.Language = old;
        panel.Dispose();
        var after = count;
        OpsisTheme.NotifyChanged();
        Assert.Equal(after, count);
    });

    // ---- new keys exist in the common file
    [Theory]
    [InlineData("ui.restart.message")]
    [InlineData("ui.restart.now")]
    [InlineData("ui.hotkey.reserved")]
    [InlineData("ui.hotkey.taken")]
    public void NewKeysExist(string key) => Assert.True(OpsisStrings.Has(key));
}
