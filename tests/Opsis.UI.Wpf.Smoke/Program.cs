using System.Diagnostics;
using System.IO;
using System.Windows.Automation.Peers;
using System.Windows.Automation.Provider;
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
        VerifyNotificationRouter();
        VerifyScopes();
        VerifyResourceReplacement();
        VerifyHostMovedScope();
        VerifyExtendedControls();
        VerifySelectionTemplates();
        VerifyFormattedComboSelection();
        VerifyDensityAndInspection();
        VerifyInspectorExport();
        VerifyPeerlessInspectionRoot();
        VerifyLiveControlDensity();
        VerifyRoleDensityAndHeadingScale();
        VerifyToggleAlignment();
        VisualAudit.Run();
        ResourceAudit();
        app.Shutdown();
    }
    private static void VerifyNotificationRouter()
    {
        var router = new NotificationRouter(2);
        var message = new NotificationMessage("release:1", "Release", "New version");
        int custom = 0, native = 0;
        bool Custom(NotificationMessage _) { custom++; return true; }
        bool Native(NotificationMessage _) { native++; return true; }
        if (router.Present(message, NotificationChannel.Custom, Custom, Native) != NotificationResult.Accepted ||
            router.Present(message, NotificationChannel.WindowsBalloon, Custom, Native) != NotificationResult.Duplicate ||
            custom != 1 || native != 0) throw new Exception("WPF channel deduplication failed.");
        var retry = message with { EventId = "release:2" };
        if (router.Present(retry, NotificationChannel.Custom, _ => false, Native) != NotificationResult.Unavailable ||
            native != 0 || router.Present(retry, NotificationChannel.WindowsBalloon, Custom, Native) != NotificationResult.Accepted ||
            native != 1 || custom != 1) throw new Exception("WPF notification retry or exclusivity failed.");
        var nested = message with { EventId = "release:3" };
        if (router.Present(nested, NotificationChannel.Custom, m =>
            router.Present(m, NotificationChannel.WindowsBalloon, Custom, Native) == NotificationResult.Unavailable, Native)
            != NotificationResult.Accepted || native != 1) throw new Exception("WPF reentrant admission failed.");
        // Reconcile the certified provider's bounded-history and failure-retry
        // coverage with the newer in-flight (Unavailable) semantics.
        if (router.Present(message, NotificationChannel.Custom, Custom, Native) != NotificationResult.Accepted ||
            custom != 2 || native != 1)
            throw new Exception("WPF bounded notification history failed.");
        var failure = message with { EventId = "release:failure" };
        bool threw = false;
        try
        {
            router.Present(failure, NotificationChannel.Custom,
                _ => throw new InvalidOperationException("fixture"), _ => throw new Exception("unexpected fallback"));
        }
        catch (InvalidOperationException ex) when (ex.Message == "fixture") { threw = true; }
        if (!threw || router.Present(failure, NotificationChannel.WindowsBalloon,
            _ => throw new Exception("unexpected fallback"), Native) != NotificationResult.Accepted || native != 2)
            throw new Exception("WPF failed presentation did not release its event identity.");

        var pendingRouter = new NotificationRouter(1);
        var pending = message with { EventId = "release:pending" };
        var other = message with { EventId = "release:other" };
        bool Never(NotificationMessage _) => throw new Exception("unexpected presentation");
        if (pendingRouter.Present(pending, NotificationChannel.Custom, m =>
        {
            if (pendingRouter.Present(m, NotificationChannel.WindowsBalloon, Never, Never) != NotificationResult.Unavailable ||
                pendingRouter.Present(other, NotificationChannel.Custom, Never, Never) != NotificationResult.Unavailable)
                throw new Exception("WPF pending identity or capacity was not reserved.");
            return false;
        }, Never) != NotificationResult.Unavailable ||
            pendingRouter.Present(pending, NotificationChannel.WindowsBalloon, Never, _ => true) != NotificationResult.Accepted ||
            pendingRouter.Present(other, NotificationChannel.Custom, _ => true, Never) != NotificationResult.Accepted)
            throw new Exception("WPF pending capacity did not recover.");
        bool invalidSeverity = false;
        try
        {
            pendingRouter.Present(message with { Severity = (NotificationSeverity)99 },
                NotificationChannel.Custom, Never, Never);
        }
        catch (ArgumentOutOfRangeException) { invalidSeverity = true; }
        if (!invalidSeverity) throw new Exception("WPF invalid severity accepted.");
        Console.WriteLine("Shared WPF notification admission: PASS");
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
    private static void VerifyHostMovedScope()
    {
        var host = new Border();
        var original = host.Resources;
        var retained = new ResourceDictionary { ["HostOnly"] = "retained" };
        using var scope = new ThemeScope(host);
        var owned = original.MergedDictionaries.Single();
        original.MergedDictionaries.Remove(owned);
        var replacement = new ResourceDictionary();
        replacement.MergedDictionaries.Add(owned);
        replacement.MergedDictionaries.Add(retained);
        host.Resources = replacement;
        scope.Apply("light");
        if (replacement.MergedDictionaries.Count != 2 ||
            !ReferenceEquals(replacement.MergedDictionaries[0], owned) ||
            !ReferenceEquals(replacement.MergedDictionaries[1], retained))
            throw new Exception("Host-moved scope was duplicated or changed resource precedence.");

        // Host moves the dictionary again and closes without another Apply.
        replacement.MergedDictionaries.Remove(owned);
        var final = new ResourceDictionary();
        final.MergedDictionaries.Add(owned);
        final.MergedDictionaries.Add(retained);
        host.Resources = final;
        scope.Dispose();
        if (final.MergedDictionaries.Count != 1 ||
            !ReferenceEquals(final.MergedDictionaries[0], retained) ||
            replacement.MergedDictionaries.Contains(owned) ||
            original.MergedDictionaries.Contains(owned))
            throw new Exception("Disposal left an owned scope in the host's new resources.");
        Console.WriteLine("Host-moved scope ownership: PASS");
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

    private static void VerifyResourceReplacement()
    {
        var host = new Border();
        var originalResource = new ResourceDictionary();
        var replacementResource = new ResourceDictionary();
        var original = host.Resources;
        original.MergedDictionaries.Add(originalResource);

        var replacement = new ResourceDictionary();
        replacement.MergedDictionaries.Add(replacementResource);
        using (var scope = new ThemeScope(host))
        {
            host.Resources = replacement;
            scope.Apply("light");
            scope.Apply("dawn");
            if (original.MergedDictionaries.Count != 1 ||
                !ReferenceEquals(original.MergedDictionaries[0], originalResource))
                throw new Exception("Scope left resources in its original host dictionary.");
            if (replacement.MergedDictionaries.Count != 2 || host.TryFindResource("OpsisBackgroundBrush") is not Brush)
                throw new Exception("Scope did not attach once to the replacement dictionary.");

            host.Resources = new ResourceDictionary();
        }

        if (replacement.MergedDictionaries.Count != 1 ||
            !ReferenceEquals(replacement.MergedDictionaries[0], replacementResource))
            throw new Exception("Dispose did not detach from the dictionary last used by the scope.");
        if (host.Resources.MergedDictionaries.Count != 0)
            throw new Exception("Dispose changed the current host dictionary.");
    }

    private static void VerifyExtendedControls()
    {
        var host = new Border();
        var panel = new StackPanel();
        host.Child = panel;
        using var scope = new ThemeScope(host);
        T Styled<T>(T control, string key) where T : FrameworkElement
        {
            try { control.Style = (Style)host.FindResource(key); }
            catch (Exception ex) { throw new InvalidOperationException("Failed to load shared WPF style: " + key, ex); }
            panel.Children.Add(control);
            return control;
        }
        var slider = Styled(new Slider { Minimum = 0, Maximum = 100, Value = 10 }, "OpsisWpfSlider");
        var progress = Styled(new ProgressBar { Minimum = 0, Maximum = 100, Value = 25 }, "OpsisWpfProgressBar");
        Styled(new ScrollBar(), "OpsisWpfScrollBar");
        Styled(new ScrollViewer { Content = new TextBlock { Text = "Scroll" }, Height = 50 }, "OpsisWpfScrollViewer");
        Styled(new PasswordBox { Password = "sample" }, "OpsisWpfPasswordBox");
        Styled(new RichTextBox(), "OpsisWpfRichTextBox");
        var grid = Styled(new DataGrid { ItemsSource = new[] { new { Name = "One" }, new { Name = "Two" } }, Height = 100 }, "OpsisWpfDataGrid");
        grid.ColumnHeaderStyle = (Style)host.FindResource("OpsisWpfDataGridColumnHeader");
        if (!double.IsNaN(grid.RowHeaderWidth))
            throw new Exception("DataGrid row-header width must retain native automatic sizing.");
        Styled(new TreeView { ItemsSource = new[] { "One", "Two" } }, "OpsisWpfTreeView");
        Styled(new Expander { Header = "Expand", Content = "Body", IsExpanded = true }, "OpsisWpfExpander");
        Styled(new GroupBox { Header = "Group", Content = "Body" }, "OpsisWpfGroupBox");
        Styled(new Separator(), "OpsisWpfSeparator");
        Styled(new Label { Content = "Label" }, "OpsisWpfLabel");
        Styled(new StatusBar(), "OpsisWpfStatusBar");
        Styled(new TextBlock { Text = "Text" }, "OpsisWpfTextBlock");
        Styled(new TextBlock { Text = "Muted" }, "OpsisWpfMutedText");
        Styled(new DatePicker(), "OpsisWpfDatePicker");
        var tooltip = new ToolTip { Style = (Style)host.FindResource("OpsisWpfToolTip"), Content = "Tip" };
        slider.ToolTip = tooltip;
        var menu = new ContextMenu { Style = (Style)host.FindResource("OpsisWpfContextMenu") };
        menu.Items.Add(new MenuItem { Style = (Style)host.FindResource("OpsisWpfMenuItem"), Header = "Action" });
        slider.ContextMenu = menu;
        var link = new System.Windows.Documents.Hyperlink { Style = (Style)host.FindResource("OpsisWpfHyperlink") };
        var dialog = new Window { Style = (Style)host.FindResource("OpsisWpfDialog") };
        dialog.Close();
        var provider = (IRangeValueProvider)new SliderAutomationPeer(slider).GetPattern(PatternInterface.RangeValue);
        provider.SetValue(70);
        if (slider.Value != 70 || progress.Value != 25 || !grid.EnableRowVirtualization || !grid.EnableColumnVirtualization)
            throw new Exception("Native range or grid behavior failed.");
        foreach (var theme in new[] { "dark", "light", "midnight", "forest", "dawn", "contrast", "heritage-dark", "heritage-light", "signatureglass" })
        {
            scope.Apply(theme);
            host.Measure(new Size(720, 1400));
            host.Arrange(new Rect(0, 0, 720, 1400));
            host.UpdateLayout();
            foreach (var control in panel.Children.OfType<Control>())
                control.ApplyTemplate();
            if (!Equals(grid.Background, host.FindResource("OpsisSurfaceBrush")) ||
                !Equals(progress.Foreground, host.FindResource("OpsisAccentBrush")))
                throw new Exception("Extended controls failed dynamic theme update: " + theme);
            if (grid.Items.Count != 2 || slider.Value != 70)
                throw new Exception("Extended control state changed across themes.");
        }
        Console.WriteLine("Extended native controls: PASS");
    }

    // Retain the private release's popup/list contract alongside the public visual audit.
    private static void VerifySelectionTemplates()
    {
        var host = new Border();
        using var scope = new ThemeScope(host);
        var panel = new StackPanel();
        host.Child = panel;
        var combo = new ComboBox { Style = (Style)host.FindResource("OpsisWpfComboBox"), ItemsSource = new[] { "One", "Two" }, SelectedIndex = 0 };
        var editable = new ComboBox { Style = (Style)host.FindResource("OpsisWpfComboBox"), IsEditable = true, Text = "Editable text" };
        var list = new ListBox { Style = (Style)host.FindResource("OpsisWpfListBox"), ItemsSource = Enumerable.Range(1,1000), Height = 70 };
        panel.Children.Add(combo);
        panel.Children.Add(editable);
        panel.Children.Add(list);
        foreach (var theme in new[] { "dark", "light", "midnight", "forest", "dawn", "contrast", "heritage-dark", "heritage-light", "signatureglass" })
        {
            scope.Apply(theme);
            host.Measure(new Size(400,200));
            host.Arrange(new Rect(0,0,400,200));
            host.UpdateLayout();
            combo.ApplyTemplate();
            editable.ApplyTemplate();
            if (combo.Template.FindName("PART_Popup", combo) is not Popup popup || popup.PopupAnimation != PopupAnimation.None ||
                editable.Template.FindName("PART_EditableTextBox", editable) is not TextBox || editable.Text != "Editable text" ||
                combo.Template.FindName("ComboFocus", combo) is not Border ||
                combo.ItemContainerStyle != host.FindResource("OpsisWpfComboItem") ||
                list.ItemContainerStyle != host.FindResource("OpsisWpfListItem") ||
                VirtualizingPanel.GetVirtualizationMode(list) != VirtualizationMode.Recycling ||
                combo.SelectedIndex != 0 || list.Items.Count != 1000)
                throw new Exception("Selection template/state contract failed: " + theme);
        }
        Console.WriteLine("Selection templates and list state: PASS");
    }

    private static void VerifyFormattedComboSelection()
    {
        var host = new Border();
        using var scope = new ThemeScope(host);
        var combo = new ComboBox
        {
            Style = (Style)host.FindResource("OpsisWpfComboBox"),
            ItemsSource = new[] { 7, 42 },
            ItemStringFormat = "{0:000}",
            SelectedIndex = 0
        };
        host.Child = combo;
        foreach (var theme in new[] { "dark", "light", "signatureglass", "contrast" })
        {
            scope.Apply(theme);
            for (int index = 0; index < 2; index++)
            {
                combo.SelectedIndex = index;
                combo.Padding = index == 0 ? new Thickness(8, 4, 8, 4) : new Thickness(18, 3, 11, 6);
                combo.HorizontalContentAlignment = index == 0 ? HorizontalAlignment.Stretch : HorizontalAlignment.Right;
                combo.VerticalContentAlignment = index == 0 ? VerticalAlignment.Center : VerticalAlignment.Bottom;
                host.Measure(new Size(300, 60));
                host.Arrange(new Rect(0, 0, 300, 60));
                host.UpdateLayout();
                combo.ApplyTemplate();
                if (combo.Template.FindName("SelectionContent", combo) is not ContentPresenter presenter ||
                    presenter.ContentStringFormat != combo.ItemStringFormat ||
                    !Equals(presenter.Content, combo.SelectedItem))
                    throw new Exception("Formatted selection lost its value or format: " + theme);
                if (combo.Template.FindName("SelectionPadding", combo) is not Border inset ||
                    inset.Padding != combo.Padding || inset.Margin != new Thickness(1, 0, 22, 0) ||
                    presenter.HorizontalAlignment != combo.HorizontalContentAlignment ||
                    presenter.VerticalAlignment != combo.VerticalContentAlignment ||
                    inset.IsHitTestVisible)
                    throw new Exception("Selection ignored live padding or alignment: " + theme);
            }
        }
        Console.WriteLine("Formatted combo selection: PASS");
    }

    private static void VerifyLiveControlDensity()
    {
        var host = new StackPanel();
        using var scope = new ThemeScope(host);
        var button = new Button { Style = (Style)host.FindResource("OpsisWpfButton") };
        var textBox = new TextBox { Style = (Style)host.FindResource("OpsisWpfTextBox") };
        var toggle = new ToggleButton { Style = (Style)host.FindResource("OpsisWpfToggle") };
        host.Children.Add(button);
        host.Children.Add(textBox);
        host.Children.Add(toggle);
        void Check(double expected)
        {
            host.Measure(new Size(400, 400));
            host.Arrange(new Rect(0, 0, 400, 400));
            host.UpdateLayout();
            foreach (var control in new Control[] { button, textBox, toggle })
                if (control.MinHeight != expected)
                    throw new Exception("Shared density did not reach " + control.GetType().Name);
        }
        Check(36);
        ScopeDensity.Apply(host, 4, 8, 12, 28, 1);
        Check(28);
        ScopeDensity.Apply(host, 8, 12, 16, 48, 1.25);
        scope.Apply("light");
        Check(48);
        try
        {
            ScopeDensity.Apply(host, 1, 2, 3, double.NaN, 1);
            throw new InvalidOperationException("Invalid control height accepted.");
        }
        catch (ArgumentOutOfRangeException) { }
        Check(48);
        if ((double)host.FindResource("OpsisSpaceS") != 8)
            throw new Exception("Rejected density update changed existing resources.");
        button.MinHeight = 60;
        ScopeDensity.Apply(host, 4, 8, 12, 36, 1);
        if (button.MinHeight != 60 || textBox.MinHeight != 36 || toggle.MinHeight != 36)
            throw new Exception("Shared density must preserve explicit consumer overrides.");
        Console.WriteLine("Live shared control density: PASS");
    }

    private static void VerifyRoleDensityAndHeadingScale()
    {
        var host = new StackPanel();
        using var scope = new ThemeScope(host);
        (Control Control, string Key, double Default)[] roles =
        [
            (new Button(), "OpsisWpfNavigationButton", 40),
            (new CheckBox(), "OpsisWpfCheckBox", 32),
            (new RadioButton(), "OpsisWpfRadioButton", 32),
            (new ListBoxItem(), "OpsisWpfListItem", 30),
            (new TabItem(), "OpsisWpfTabItem", 34),
            (new Slider(), "OpsisWpfSlider", 30),
            (new ComboBox(), "OpsisWpfComboBox", 36),
            (new PasswordBox(), "OpsisWpfPasswordBox", 36),
            (new DatePicker(), "OpsisWpfDatePicker", 36)
        ];
        foreach (var role in roles)
        {
            role.Control.Style = (Style)host.FindResource(role.Key);
            host.Children.Add(role.Control);
        }
        var page = new TextBlock { Text = "Page", Style = (Style)host.FindResource("OpsisWpfPageHeading") };
        var section = new TextBlock { Text = "Section", Style = (Style)host.FindResource("OpsisWpfSectionHeading") };
        host.Children.Add(page);
        host.Children.Add(section);
        foreach (var role in roles)
            if (role.Control.MinHeight != role.Default) throw new Exception("Default changed: " + role.Key);
        if (page.FontSize != 24 || section.FontSize != 18) throw new Exception("Heading defaults changed.");
        ScopeDensity.Apply(host, 4, 8, 12, 48, 1.5);
        scope.Apply("signatureglass");
        foreach (var role in roles)
            if (role.Control.MinHeight != 48) throw new Exception("Density not applied: " + role.Key);
        if (page.FontSize != 36 || section.FontSize != 27) throw new Exception("Heading scale not applied.");
        roles[0].Control.MinHeight = 64;
        section.FontSize = 20;
        ScopeDensity.Apply(host, 4, 8, 12, 28, 1);
        if (roles[0].Control.MinHeight != 64 || section.FontSize != 20 || page.FontSize != 24)
            throw new Exception("Local overrides must win over shared density.");
        try { ScopeDensity.Apply(host, 4, 8, 12, 50, double.MaxValue); throw new Exception("Overflow accepted."); }
        catch (ArgumentOutOfRangeException) { }
        if (roles[1].Control.MinHeight != 28 || page.FontSize != 24)
            throw new Exception("Rejected text scale changed resources.");
        Console.WriteLine("Shared role density and heading scale: PASS");
    }

    private static void VerifyPeerlessInspectionRoot()
    {
        var root = new StackPanel();
        var left = new Button { Content = "First" };
        var right = new Button { Content = "Second", IsEnabled = false };
        System.Windows.Automation.AutomationProperties.SetName(left, "First action");
        System.Windows.Automation.AutomationProperties.SetName(right, "Second action");
        root.Children.Add(new Border { Child = left });
        root.Children.Add(new Border { Child = new StackPanel { Children = { right } } });
        var window = new Window
        {
            Content = root, Width = 300, Height = 200, ShowInTaskbar = false,
            Left = -32000, Top = -32000
        };
        try
        {
            window.Show();
            window.UpdateLayout();
            var found = AutomationInspector.Inspect(root);
            var actions = found.Where(e => e.ControlType == "Button").ToArray();
            if (actions.Length != 2 || actions[0].Name != "First action" ||
                actions[1].Name != "Second action" || actions[0].Path == actions[1].Path ||
                !actions[0].Enabled || actions[1].Enabled)
                throw new Exception("Peerless view inspection lost, duplicated or reordered native actions.");
            var direct = AutomationInspector.Inspect(left);
            if (direct.Count(e => e.Name == "First action") != 1)
                throw new Exception("Direct peer inspection no longer reports the control exactly once.");
        }
        finally { window.Close(); }
        Console.WriteLine("Peerless view automation inspection: PASS");
    }

    private static void VerifyInspectorExport()
    {
        var root = new StackPanel();
        using var scope = new ThemeScope(root);
        var box = new PasswordBox { Password = "synthetic-password-never-export" };
        System.Windows.Automation.AutomationProperties.SetName(box, "Password label");
        root.Children.Add(box);
        var window = new Window { Content = root, Width = 300, Height = 150,
            ShowInTaskbar = false, Left = -32000, Top = -32000 };
        try
        {
            window.Show();
            window.UpdateLayout();
            root.Resources["OpsisTextBrush"] = Brushes.Black;
            root.Resources["OpsisBackgroundBrush"] = Brushes.Black;
            var rows = AutomationInspector.InspectContrast(root);
            if (rows.Count != 7 || rows.Single(r => r.Pair == "text/background").Readable != false)
                throw new Exception("Insufficient contrast was not reported.");
            root.Resources["OpsisBackgroundBrush"] = new SolidColorBrush(Colors.White) { Opacity = .5 };
            if (AutomationInspector.InspectContrast(root).Single(r => r.Pair == "text/background").Readable != null)
                throw new Exception("Translucent palette was incorrectly certified.");
            string json = AutomationInspector.Export(root);
            if (json.Contains(box.Password, StringComparison.Ordinal) || !json.Contains("Password label", StringComparison.Ordinal))
                throw new Exception("Protected name/value contract failed.");
            using var report = System.Text.Json.JsonDocument.Parse(json);
            if (report.RootElement.GetProperty("Contrast").GetArrayLength() != 7 ||
                report.RootElement.GetProperty("Schema").GetInt32() != 1)
                throw new Exception("Inspector export schema failed.");
            Console.WriteLine("WPF scoped inspection export: PASS");
        }
        finally { window.Close(); }
    }

    private static void VerifyDensityAndInspection()
    {
        var view = new StackPanel();
        ScopeDensity.Apply(view, 6, 9, 12, 28, 1.5);
        var button = new Button { Content = "Save" };
        view.Children.Add(button);
        System.Windows.Automation.AutomationProperties.SetName(button, "Save file");
        var window = new Window { Content = view, Width = 200, Height = 100, ShowInTaskbar = false, Left = -32000, Top = -32000 };
        window.Show();
        var found = AutomationInspector.Inspect(window);
        window.Close();
        if ((double)view.FindResource("OpsisSpaceM") != 9 || (double)view.FindResource("OpsisTextScale") != 1.5 ||
            !found.Any(e => e.ControlType == "Button" && e.Name == "Save file" && e.Focusable))
            throw new Exception("Density or automation inspection contract failed");
        Console.WriteLine("Density resources and automation inspection: PASS");
    }
}
