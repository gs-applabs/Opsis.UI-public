using System.Text.Json;
using Xunit;

namespace Opsis.UI.Tests;

[Collection("ui")]
public class R5CoreTests
{
    private const int Ctrl = (int)HotkeyModifiers.Ctrl;

    private static UiCommand Command(string id, string title, Action? run = null, Shortcut? key = null) =>
        new(id, "tests", () => title, run ?? (() => { })) { DefaultShortcut = key };

    [Fact]
    public void OneOwnerPerCommandIdAndIdsHaveAShape()
    {
        var r = new CommandRegistry();
        r.Register(Command("app.file.open", "Open"));
        Assert.Throws<InvalidOperationException>(() => r.Register(Command("app.file.open", "Other")));
        Assert.Throws<ArgumentException>(() => r.Register(Command("Open File", "Open")));
        Assert.Throws<ArgumentException>(() => r.Register(Command("app.file.open\n", "Open")));
    }

    [Fact]
    public void SearchIgnoresAccentsAndFinalSigma()
    {
        var r = new CommandRegistry();
        r.Register(Command("app.view.settings", "Ρυθμίσεις εμφάνισης"));
        r.Register(Command("app.file.print", "Εκτύπωση"));
        Assert.Equal("app.view.settings", Assert.Single(r.Search("ΡΥΘΜΙΣΕΙΣ εμφαν")).Id);
        Assert.Equal(2, r.Search("").Count);
        Assert.Empty(r.Search("δεν υπάρχει"));
    }

    [Theory]
    [InlineData(HotkeyModifiers.None, 'A', BindResult.NeedsModifier)]
    [InlineData(HotkeyModifiers.Shift, 'A', BindResult.NeedsModifier)]
    [InlineData(HotkeyModifiers.Ctrl, 'C', BindResult.Reserved)]
    [InlineData(HotkeyModifiers.Win, 'E', BindResult.NeedsModifier)]
    [InlineData(HotkeyModifiers.Win | HotkeyModifiers.Ctrl, 'J', BindResult.Reserved)]
    [InlineData(HotkeyModifiers.Alt, 0x73, BindResult.Reserved)]
    [InlineData(HotkeyModifiers.None, 0x74, BindResult.Bound)]
    public void WindowsAndOfficeChordsAreRefused(HotkeyModifiers modifiers, int key, BindResult expected)
    {
        var r = new CommandRegistry();
        r.Register(Command("app.a.b", "A"));
        Assert.Equal(expected, r.Bind("app.a.b", new Shortcut(modifiers, key)));
    }

    [Fact]
    public void ShortcutsAreUniqueSurviveARoundTripAndRunOnlyWhenAllowed()
    {
        var chord = new Shortcut(HotkeyModifiers.Ctrl, 'K');
        CommandRegistry Make(Action run)
        {
            var r = new CommandRegistry();
            r.Register(Command("app.a.b", "A", run, chord));
            r.Register(Command("app.c.d", "B"));
            return r;
        }
        var ran = 0;
        var first = Make(() => ran++);
        Assert.Equal(BindResult.InUse, first.Bind("app.c.d", chord));
        Assert.Equal(BindResult.Bound, first.Bind("app.a.b", null));
        Assert.Equal(BindResult.Bound, first.Bind("app.c.d", chord));
        var second = Make(() => ran++);
        Assert.Empty(second.ImportOverrides(first.ExportOverrides()));
        Assert.Equal(chord, second.ShortcutOf("app.c.d"));
        Assert.Null(second.ShortcutOf("app.a.b"));
        Assert.Equal(new[] { "gone.a.b", "app.a.b" }.Order(), second.ImportOverrides(new Dictionary<string, string> { ["gone.a.b"] = $"{Ctrl}:75", ["app.a.b"] = "x:y" }).Order());
        Assert.True(second.TryHandle(HotkeyModifiers.Ctrl, 'K'));
        Assert.Equal(1, ran);

        var blocked = new CommandRegistry();
        blocked.Register(Command("app.a.b", "A", () => ran++) with { CanExecute = () => false });
        Assert.False(blocked.TryExecute("app.a.b"));
        Assert.Equal(1, ran);
    }

    [Fact]
    public void ShortcutSwapAndCycleSurviveASettingsRoundTrip()
    {
        CommandRegistry Make()
        {
            var registry = new CommandRegistry();
            foreach (var (id, key) in new[] { ("app.a.b", 'K'), ("app.b.c", 'J'), ("app.c.d", 'Q') })
                registry.Register(Command(id, id, key: new Shortcut(HotkeyModifiers.Ctrl, key)));
            return registry;
        }
        var original = Make();
        Assert.Equal(BindResult.Bound, original.Bind("app.a.b", null));
        Assert.Equal(BindResult.Bound, original.Bind("app.c.d", new Shortcut(HotkeyModifiers.Ctrl, 'K')));
        Assert.Equal(BindResult.Bound, original.Bind("app.b.c", new Shortcut(HotkeyModifiers.Ctrl, 'Q')));
        Assert.Equal(BindResult.Bound, original.Bind("app.a.b", new Shortcut(HotkeyModifiers.Ctrl, 'J')));
        var restored = Make();
        Assert.Empty(restored.ImportOverrides(original.ExportOverrides()));
        foreach (var c in original.All)
            Assert.Equal(original.ShortcutOf(c.Id), restored.ShortcutOf(c.Id));
    }

    [Fact]
    public void InvalidOverrideFallbackCannotCreateADuplicateShortcut()
    {
        var registry = new CommandRegistry();
        registry.Register(Command("app.a.b", "A", key: new Shortcut(HotkeyModifiers.Ctrl, 'K')));
        registry.Register(Command("app.b.c", "B", key: new Shortcut(HotkeyModifiers.Ctrl, 'J')));
        registry.Register(Command("app.c.d", "C"));
        var skipped = registry.ImportOverrides(new Dictionary<string, string>
        {
            ["app.a.b"] = $"{Ctrl}:74", ["app.b.c"] = $"{Ctrl}:0", ["app.c.d"] = null!
        });
        Assert.Equal(3, skipped.Count);
        Assert.Equal(new Shortcut(HotkeyModifiers.Ctrl, 'K'), registry.ShortcutOf("app.a.b"));
        Assert.Equal(new Shortcut(HotkeyModifiers.Ctrl, 'J'), registry.ShortcutOf("app.b.c"));
        Assert.Null(registry.ShortcutOf("app.c.d"));
    }

    [Theory]
    [InlineData(16, 75)]
    [InlineData(2, 0)]
    [InlineData(2, 65536)]
    public void InvalidNativeShortcutCodesAreNotAccepted(int modifiers, int key)
    {
        var registry = new CommandRegistry();
        registry.Register(Command("app.a.b", "A"));
        Assert.Equal(BindResult.Reserved, registry.Bind("app.a.b", new Shortcut((HotkeyModifiers)modifiers, key)));
    }

    [Fact]
    public void RegistrationCannotIntroduceConflictingDefaultsWhileAKeyIsOverridden()
    {
        var registry = new CommandRegistry();
        var key = new Shortcut(HotkeyModifiers.Ctrl, 'K');
        registry.Register(Command("app.a.b", "A", key: key));
        registry.Bind("app.a.b", null);
        Assert.Throws<InvalidOperationException>(() => registry.Register(Command("app.b.c", "B", key: key)));
        Assert.Single(registry.All);
    }

    [Fact]
    public void EventsNeedConsentAndAreDeliveredOnce()
    {
        var type = new LocalEventType<int>("tests.number");
        var hub = new LocalEventHub((party, _, _) => party != "stranger", historyLimit: 2);
        var got = new List<int>();
        var failures = 0;
        hub.HandlerFailed += (_, _) => failures++;
        Assert.Null(hub.Subscribe("stranger", type, _ => { }));
        Assert.NotNull(hub.Subscribe("broken", type, _ => throw new InvalidOperationException()));
        var mine = hub.Subscribe("app", type, e => got.Add(e.Data))!;
        LocalEvent<int> E(string id, int n) => new(id, DateTimeOffset.UnixEpoch, n);
        Assert.Equal(PublishResult.Denied, hub.Publish("stranger", type, E("1", 0)));
        Assert.Equal(PublishResult.Delivered, hub.Publish("app", type, E("1", 1)));
        Assert.Equal(PublishResult.Duplicate, hub.Publish("app", type, E("1", 1)));
        hub.Publish("app", type, E("2", 2));
        hub.Publish("app", type, E("3", 3));
        Assert.Equal(new[] { 1, 2, 3 }, got);
        Assert.Equal(3, failures);
        var replayed = new List<int>();
        hub.Subscribe("late", type, e => replayed.Add(e.Data), replay: true);
        Assert.Equal(new[] { 2, 3 }, replayed);
        hub.Revoke("app", EventCapability.Subscribe, type.Name);
        hub.Publish("app", type, E("4", 4));
        Assert.Equal(3, got.Count);
        mine.Dispose();
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void EventRevocationOrDisposalDuringDeliverySkipsLaterSnapshotTargets(bool revoke)
    {
        var type = new LocalEventType<int>("tests.revoke");
        var hub = new LocalEventHub((_, _, _) => true);
        IDisposable? later = null;
        using var first = hub.Subscribe("first", type, _ =>
        {
            if (revoke) hub.Revoke("later", EventCapability.Subscribe, type.Name);
            else later!.Dispose();
        });
        int deliveries = 0;
        later = hub.Subscribe("later", type, _ => deliveries++);
        using (later)
        {
            Assert.Equal(PublishResult.Delivered,
                hub.Publish("publisher", type, new LocalEvent<int>("1", DateTimeOffset.UnixEpoch, 1)));
            Assert.Equal(0, deliveries);
        }
    }

    [Theory]
    [InlineData(EventCapability.Publish)]
    [InlineData(EventCapability.Subscribe)]
    public void ConsentDecisionCannotReinstateARevocationDuringTheCallback(EventCapability capability)
    {
        var type = new LocalEventType<int>("tests.consent");
        LocalEventHub? hub = null;
        hub = new LocalEventHub((party, requested, name) =>
        {
            if (requested == capability) hub!.Revoke(party, requested, name);
            return true;
        });
        if (capability == EventCapability.Publish)
            Assert.Equal(PublishResult.Denied, hub.Publish("app", type, new LocalEvent<int>("1", DateTimeOffset.UnixEpoch, 1)));
        else
            Assert.Null(hub.Subscribe("app", type, _ => throw new Exception("Revoked subscription ran")));
    }

    [Fact]
    public void FailingEventDiagnosticsCannotStopOtherSubscribers()
    {
        var type = new LocalEventType<int>("tests.failure");
        var hub = new LocalEventHub((_, _, _) => true);
        hub.HandlerFailed += (_, _) => throw new InvalidOperationException("diagnostic failed");
        int reported = 0, delivered = 0;
        hub.HandlerFailed += (_, _) => reported++;
        using var broken = hub.Subscribe("broken", type, _ => throw new InvalidOperationException("subscriber failed"));
        using var healthy = hub.Subscribe("healthy", type, _ => delivered++);
        Assert.Equal(PublishResult.Delivered, hub.Publish("publisher", type, new LocalEvent<int>("1", DateTimeOffset.UnixEpoch, 1)));
        Assert.Equal(1, reported);
        Assert.Equal(1, delivered);
    }

    [Fact]
    public void DensityAndTextScaleAreIndependentAndClamped()
    {
        var comfort = new DensityPreference();
        Assert.Equal(OpsisTokens.SpaceL, comfort.Space(OpsisTokens.SpaceL));
        Assert.Equal(OpsisTokens.ControlHeight, comfort.ControlHeight);
        var compactBigText = new DensityPreference { Density = UiDensity.Compact, TextScale = 9 };
        Assert.True(compactBigText.Space(16) < 16);
        Assert.Equal(26f, compactBigText.Font(13));
        Assert.Equal(64, compactBigText.ControlHeight);
        Assert.Contains("--opsis-text-scale:2", compactBigText.ToCss());
        var damaged = new DensityPreference { Density = (UiDensity)99, TextScale = float.NaN };
        Assert.Equal(16, damaged.Space(16));
        Assert.Equal(13f, damaged.Font(13));
    }

    [Fact]
    public void LayoutRestoresSplitAndDockedPanelsAndNeverOverflows() => Sta.Run(() =>
    {
        SplitContainer Split() => new() { Name = "split", Size = new Size(400, 200) };
        Panel Side() => new() { Name = "side", Dock = DockStyle.Left, Width = 120 };
        var split = Split(); var side = Side();
        using var form = Sta.Host(split, side);
        split.SplitterDistance = 150;
        side.Dock = DockStyle.Right; side.Width = 90; side.Visible = false;
        var saved = new LayoutProfile { Mode = LayoutMode.Pro };
        saved.Capture(split, side);
        var path = Path.Combine(Directory.CreateTempSubdirectory().FullName, "layout.json");
        Assert.True(new SettingsStore<LayoutProfile>(path).Save(saved));
        var loaded = new SettingsStore<LayoutProfile>(path).Load();
        var split2 = Split(); var side2 = Side();
        using var other = Sta.Host(split2, side2);
        loaded.Restore(split2, side2);
        Assert.Equal(LayoutMode.Pro, loaded.Mode);
        Assert.Equal(split.SplitterDistance, split2.SplitterDistance);
        Assert.Equal(DockStyle.Right, side2.Dock);
        Assert.Equal(90, side2.Width);
        Assert.False(side2.Visible);
        loaded.Panels["side"].Size = int.MaxValue;
        loaded.Panels["split"].Size = -5;
        loaded.Restore(split2, side2);
        Assert.True(side2.Width <= other.ClientSize.Width);
        Assert.Throws<ArgumentException>(() => saved.Capture(new Panel()));
    });

    [Fact]
    public void LayoutCaptureRejectsAmbiguousNamesWithoutPartialMutation() => Sta.Run(() =>
    {
        using var first = new Panel { Name = "side", Dock = DockStyle.Left, Width = 100 };
        using var duplicate = new Panel { Name = "side", Dock = DockStyle.Right, Width = 200 };
        using var unnamed = new Panel();
        var profile = new LayoutProfile();
        profile.Panels["side"] = new PanelState { Size = 30, Dock = DockStyle.Left };
        var original = profile.Panels["side"];
        Assert.Throws<ArgumentException>(() => profile.Capture(first, duplicate));
        Assert.Same(original, profile.Panels["side"]);
        Assert.Throws<ArgumentException>(() => profile.Capture(first, unnamed));
        Assert.Same(original, profile.Panels["side"]);
        Assert.Single(profile.Panels);
    });

    [Fact]
    public void LayoutRestoreSkipsMalformedSavedEntriesAndRetainsOtherPanels() => Sta.Run(() =>
    {
        using var invalid = new Panel { Name = "invalid", Dock = DockStyle.Left, Width = 80 };
        using var valid = new Panel { Name = "valid", Dock = DockStyle.Right, Width = 120 };
        using var form = Sta.Host(invalid, valid);
        var profile = new LayoutProfile();
        profile.Panels["invalid"] = null!;
        profile.Panels["valid"] = new PanelState { Dock = DockStyle.Right, Size = 65, Visible = true };
        int before = invalid.Width;
        profile.Restore(invalid, valid);
        Assert.Equal(before, invalid.Width);
        Assert.Equal((int)Math.Round(65 * valid.DeviceDpi / 96f), valid.Width);
        profile.Panels = null!;
        profile.Restore(invalid, valid);
        profile.Capture(valid);
        Assert.Single(profile.Panels);
    });

    [Theory]
    [InlineData(DockStyle.Fill)]
    [InlineData(DockStyle.None)]
    public void LayoutRestoreDoesNotResizeHostOwnedGeometry(DockStyle dock) => Sta.Run(() =>
    {
        using var panel = new Panel { Name = "content", Dock = dock, Size = new Size(200, 150) };
        var profile = new LayoutProfile();
        profile.Panels["content"] = new PanelState { Dock = dock, Size = 10, Visible = true };
        var original = panel.Size;
        profile.Restore(panel);
        Assert.Equal(original, panel.Size);
        Assert.Equal(dock, panel.Dock);
    });

    [Fact]
    public void InspectorReportsMissingNamesAndUnreadableText() => Sta.Run(() =>
    {
        var bad = new Label { Text = "faint", ForeColor = Color.FromArgb(40, 40, 40), BackColor = Color.Black };
        var good = new Label { Text = "clear", ForeColor = Color.White, BackColor = Color.Black };
        var unnamed = new FlatSlider();
        var named = new FlatSlider { AccessibleName = "Volume" };
        using var form = Sta.Host(unnamed, bad, good, named);   // a label before a control would lend it its name
        var report = AccessibilityInspector.Inspect(form);
        Assert.Contains("low-contrast", report.Single(c => c.Path.EndsWith("Label[1]")).Issues);
        Assert.Empty(report.Single(c => c.Path.EndsWith("Label[2]")).Issues);
        Assert.Contains("no-name", report.Single(c => c.Path.EndsWith("FlatSlider[0]")).Issues);
        Assert.Equal("Volume", report.Single(c => c.Path.EndsWith("FlatSlider[3]")).Name);
        var json = AccessibilityInspector.Export(form);
        Assert.Equal(json, AccessibilityInspector.Export(form));
        Assert.Equal(35, JsonDocument.Parse(json).RootElement.GetProperty("Themes").GetArrayLength());
    });

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void InspectorRedactsMaskedTextEditors(bool useSystemMask) => Sta.Run(() =>
    {
        const string secret = "synthetic-password-never-export";
        using var box = new TextBox { AccessibleName = "Password", Text = secret };
        if (useSystemMask) box.UseSystemPasswordChar = true;
        else box.PasswordChar = '*';
        using var form = Sta.Host(box);
        var row = AccessibilityInspector.Inspect(form).Single(c => c.Name == "Password");
        Assert.Null(row.Value);
        Assert.DoesNotContain(secret, AccessibilityInspector.Export(form));
    });

    [Fact]
    public void InspectorDoesNotReadProtectedPeerNameOrValue() => Sta.Run(() =>
    {
        using var control = new ProtectedEditor { AccessibleName = "Protected editor" };
        using var form = Sta.Host(control);
        var row = AccessibilityInspector.Inspect(control).Single();
        Assert.Equal("Protected editor", row.Name);
        Assert.Null(row.Value);
        Assert.Contains("Protected", row.State);
    });

    private sealed class ProtectedEditor : Control
    {
        protected override AccessibleObject CreateAccessibilityInstance() => new ProtectedPeer(this);
        private sealed class ProtectedPeer(Control owner) : ControlAccessibleObject(owner)
        {
            public override AccessibleStates State => AccessibleStates.Protected;
            public override string? Name { get => throw new InvalidOperationException("Protected name getter must not be read"); set { } }
            public override string? Value { get => throw new InvalidOperationException("Protected value getter must not be read"); set { } }
        }
    }

    [Fact]
    public void InspectorDoesNotRoundFailingContrastIntoAPass() => Sta.Run(() =>
    {
        var fore = Color.FromArgb(1, 131, 115);
        using var label = new Label { Text = "Near threshold", ForeColor = fore, BackColor = Color.Black };
        using var form = Sta.Host(label);
        var actual = Contrast.Ratio(fore, Color.Black);
        Assert.InRange(actual, 4.495, 4.499999);
        var row = AccessibilityInspector.Inspect(label).Single();
        Assert.Equal(4.5, row.Contrast);
        Assert.Contains("low-contrast", row.Issues);
    });

    private static readonly PrintQueueInfo[] Queues = { new("Office", true, new[] { "A4" }, 99) };

    [Theory]
    [InlineData("", "1,2,3,4,5,6")]
    [InlineData("2-3, 5,2", "2,3,5")]
    [InlineData("0", null)]
    [InlineData("4-2", null)]
    [InlineData("7", null)]
    [InlineData("1-2-3", null)]
    [InlineData("a", null)]
    [InlineData("1,,2", null)]
    public void PageRanges(string text, string? expected)
    {
        var pages = SharedPrinting.ParsePages(text, 6);
        Assert.Equal(expected, pages is null ? null : string.Join(",", pages));
    }

    [Fact]
    public void HugePrintSelectionsRemainIndexableWithoutExpandingEveryPage()
    {
        var all = SharedPrinting.ParsePages("", int.MaxValue)!;
        Assert.Equal(int.MaxValue, all.Count);
        Assert.Equal(1, all[0]);
        Assert.Equal(int.MaxValue, all[int.MaxValue - 1]);
        Assert.Equal(new[] { 1, 2, 3 }, all.Take(3));
        Assert.Throws<ArgumentOutOfRangeException>(() => all[-1]);
        Assert.Throws<ArgumentOutOfRangeException>(() => all[int.MaxValue]);
        var sparse = SharedPrinting.ParsePages("2147483646-2147483647,3-5,1-4,5", int.MaxValue)!;
        Assert.Equal(new[] { 1, 2, 3, 4, 5, int.MaxValue - 1, int.MaxValue }, sparse.ToArray());
        var merged = SharedPrinting.ParsePages("1-2147483646,2147483647", int.MaxValue)!;
        Assert.Equal(int.MaxValue, merged.Count);
        Assert.Equal(int.MaxValue, merged[int.MaxValue - 1]);
        Assert.Equal(PrintProblem.None, SharedPrinting.Validate(new PrintRequest("Office"), Queues, int.MaxValue));
    }

    [Fact]
    public void NullPageSelectionCannotSilentlyAuthorizeAllPages()
    {
        Assert.Null(SharedPrinting.ParsePages(null, 10));
        Assert.Equal(PrintProblem.BadPageRange, SharedPrinting.Validate(
            new PrintRequest("Office") { Pages = null! }, Queues, 10));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void ExtremeMarginsCannotWrapIntoValidTotals(bool horizontal)
    {
        var request = new PrintRequest("Office");
        request = horizontal
            ? request with { MarginLeft = int.MaxValue, MarginRight = int.MaxValue }
            : request with { MarginTop = int.MaxValue, MarginBottom = int.MaxValue };
        Assert.Equal(PrintProblem.BadMargins, SharedPrinting.Validate(request, Queues, 1));
    }

    [Fact]
    public void CopyCountCannotExceedNativePrinterSettingsRepresentation()
    {
        var queues = new[] { new PrintQueueInfo("Office", true, new[] { "A4" }, int.MaxValue) };
        Assert.Equal(PrintProblem.None, SharedPrinting.Validate(
            new PrintRequest("Office") { Copies = short.MaxValue }, queues, 1));
        Assert.Equal(PrintProblem.BadCopies, SharedPrinting.Validate(
            new PrintRequest("Office") { Copies = short.MaxValue + 1 }, queues, 1));
    }

    [Fact]
    public void PrintRequestsAreCheckedAgainstTheQueuesThatExistNow()
    {
        var ok = new PrintRequest("Office") { Paper = "A4" };
        Assert.Equal(PrintProblem.None, SharedPrinting.Validate(ok, Queues, 3));
        Assert.Equal(PrintProblem.NoPrinters, SharedPrinting.Validate(ok, Array.Empty<PrintQueueInfo>(), 3));
        Assert.Equal(PrintProblem.QueueRemoved, SharedPrinting.Validate(ok with { Queue = "Gone" }, Queues, 3));
        Assert.Equal(PrintProblem.BadCopies, SharedPrinting.Validate(ok with { Copies = 100 }, Queues, 3));
        Assert.Equal(PrintProblem.UnknownPaper, SharedPrinting.Validate(ok with { Paper = "B0" }, Queues, 3));
        Assert.Equal(PrintProblem.BadMargins, SharedPrinting.Validate(ok with { MarginLeft = -1 }, Queues, 3));
        Assert.Equal(PrintProblem.BadPageRange, SharedPrinting.Validate(ok with { Pages = "9" }, Queues, 3));
    }

    [Theory]
    [InlineData("blank")]
    [InlineData("copies")]
    [InlineData("margin")]
    public void InvalidPrintApplyParametersFailBeforeChangingDocument(string problem)
    {
        using var document = new System.Drawing.Printing.PrintDocument();
        document.DocumentName = "Existing document";
        var before = document.PrinterSettings;
        var request = new PrintRequest("Office");
        request = problem switch
        {
            "blank" => request with { Queue = "" },
            "copies" => request with { Copies = short.MaxValue + 1 },
            _ => request with { MarginLeft = int.MaxValue, MarginRight = int.MaxValue }
        };
        Assert.ThrowsAny<ArgumentException>(() => SharedPrinting.Apply(request, document));
        Assert.Same(before, document.PrinterSettings);
        Assert.Equal("Existing document", document.DocumentName);
    }

    [Fact]
    public void SystemQueuesCanBeListedWithoutPrinting() => Assert.All(new SystemPrintQueues().Refresh(), q => Assert.NotEmpty(q.Name));
}
