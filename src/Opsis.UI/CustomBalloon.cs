namespace Opsis.UI;

/// <summary>Host-owned action: never interpret notification text as a command or URL.</summary>
public sealed record NotificationAction(string Label, Action Invoke, bool Primary = false)
{
    /// <summary>For informational actions (e.g. release notes) the host may keep the balloon open.</summary>
    public bool CloseOnInvoke { get; init; } = true;
}

/// <summary>
/// One shared themed custom balloon per application, on its existing UI thread.
/// The host decides whether to present (quiet hours, foreground, opt-out and router).
/// No timer, additional tray icon, queue, installer or autonomous actions.
/// </summary>
public sealed class CustomBalloonPresenter : IDisposable
{
    private readonly int uiThread = Environment.CurrentManagedThreadId;
    private BalloonWindow? active;
    private bool disposed, presenting;

    public bool IsShowing => active is { IsDisposed: false, Visible: true };

    public bool TryShow(NotificationMessage message, string applicationName, Icon applicationIcon,
        IReadOnlyList<NotificationAction>? actions = null, Point? monitorAnchor = null)
    {
        VerifyThread();
        ObjectDisposedException.ThrowIf(disposed, this);
        ArgumentNullException.ThrowIfNull(message);
        ArgumentNullException.ThrowIfNull(applicationIcon);
        if (string.IsNullOrWhiteSpace(applicationName) || string.IsNullOrWhiteSpace(message.Title) ||
            string.IsNullOrWhiteSpace(message.Body))
            throw new ArgumentException("Application name, title and body are required.");
        if (!Enum.IsDefined(message.Severity))
            throw new ArgumentOutOfRangeException(nameof(message), "Invalid severity.");
        if (presenting || IsShowing) return false;
        // Hold the admission guard before enumerating host-supplied actions,
        // disposing a hidden predecessor, or entering native Show callbacks.
        presenting = true;
        BalloonWindow? window = null;
        try
        {
            var snapshot = SnapshotActions(actions);
            if (disposed) return false;
            var predecessor = active;
            active = null;
            predecessor?.Dispose();
            if (disposed) return false;
            var screen = Screen.FromPoint(monitorAnchor ?? Cursor.Position);
            window = new BalloonWindow(message, applicationName, applicationIcon, snapshot, screen);
            if (disposed) { window.Dispose(); return false; }
            active = window;
            var owned = window;
            owned.Disposed += (_, _) =>
            {
                if (ReferenceEquals(active, owned)) active = null;
            };
            window.Show();
            if (!disposed && ReferenceEquals(active, window) && !window.IsDisposed && window.Visible) return true;
            if (ReferenceEquals(active, window)) active = null;
            window.Dispose();
            return false;
        }
        catch
        {
            if (ReferenceEquals(active, window)) active = null;
            window?.Dispose();
            throw;
        }
        finally { presenting = false; }
    }

    private void VerifyThread()
    {
        if (Environment.CurrentManagedThreadId != uiThread)
            throw new InvalidOperationException("The notification presenter belongs to its UI thread.");
    }

    public void Dispose()
    {
        VerifyThread();
        if (disposed) return;
        disposed = true;
        var window = active;
        active = null;
        if (window is not null)
        {
            try { window.Close(); }
            finally { window.Dispose(); }
        }
    }

    internal static NotificationAction[] SnapshotActions(IReadOnlyList<NotificationAction>? actions)
    {
        if (actions is null) return [];
        if (actions.Count is < 0 or > 4)
            throw new ArgumentException("At most four application actions are supported.", nameof(actions));
        // A host-supplied IReadOnlyList can report a small Count but enumerate
        // indefinitely. Never materialize it unbounded on the presentation thread.
        var snapshot = new List<NotificationAction>(4);
        bool hasPrimary = false;
        foreach (var action in actions)
        {
            if (snapshot.Count == 4)
                throw new ArgumentException("At most four application actions are supported.", nameof(actions));
            if (action is null || string.IsNullOrWhiteSpace(action.Label) || action.Invoke is null ||
                (action.Primary && hasPrimary))
                throw new ArgumentException("Actions require labels and callbacks, with at most one primary action.", nameof(actions));
            hasPrimary |= action.Primary;
            snapshot.Add(action);
        }
        return snapshot.ToArray();
    }

    internal static Rectangle Place(Rectangle workArea, Size desired, int gap)
    {
        if (workArea.Width <= 0 || workArea.Height <= 0) return Rectangle.Empty;
        gap = Math.Clamp(gap, 0, Math.Min(workArea.Width, workArea.Height) / 4);
        int width = Math.Clamp(desired.Width, 1, workArea.Width - 2 * gap);
        int height = Math.Clamp(desired.Height, 1, workArea.Height - 2 * gap);
        return new Rectangle(workArea.Right - gap - width, workArea.Bottom - gap - height, width, height);
    }

    internal sealed class BalloonWindow : Form
    {
        private readonly Screen screen;
        private readonly NotificationMessage message;
        private readonly Bitmap artwork;
        private readonly Label appLabel = new() { Dock = DockStyle.Fill, AutoEllipsis = true, TextAlign = ContentAlignment.MiddleLeft };
        private readonly Label titleLabel = new() { Dock = DockStyle.Fill, AutoEllipsis = true, TextAlign = ContentAlignment.MiddleLeft };
        private readonly TextBox body = new() { Dock = DockStyle.Fill, ReadOnly = true, Multiline = true,
            ScrollBars = ScrollBars.Vertical, WordWrap = true, BorderStyle = BorderStyle.None, TabStop = true };
        private readonly TableLayoutPanel layout = new() { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4 };
        private readonly TableLayoutPanel footer = new() { Dock = DockStyle.Fill, ColumnCount = 2 };
        private readonly FlatButton close = new() { Text = OpsisStrings.T("ui.close"), AutoSize = false, Dock = DockStyle.Fill };
        private readonly IDisposable? live;
        private Font? titleFont;
        private readonly int actionRows;
        private bool invokingAction;

        public BalloonWindow(NotificationMessage message, string applicationName, Icon icon,
            NotificationAction[] actions, Screen screen)
        {
            this.message = message;
            this.screen = screen;
            actionRows = (actions.Length + 2) / 2;
            Text = applicationName + " — " + message.Title;
            AccessibleName = Text;
            AccessibleDescription = message.Body;
            AccessibleRole = AccessibleRole.Alert;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            AutoScaleMode = AutoScaleMode.Dpi;
            KeyPreview = true;
            Padding = new Padding(12);
            RightToLeft = System.Globalization.CultureInfo.GetCultureInfo(OpsisStrings.Language).TextInfo.IsRightToLeft
                ? RightToLeft.Yes : RightToLeft.No;

            artwork = icon.ToBitmap();
            var header = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1, Margin = Padding.Empty };
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 40));
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            header.Controls.Add(new PictureBox { Dock = DockStyle.Fill, Image = artwork,
                SizeMode = PictureBoxSizeMode.Zoom, Margin = new Padding(0, 0, 6, 0), TabStop = false }, 0, 0);
            appLabel.Text = applicationName;
            header.Controls.Add(appLabel, 1, 0);
            titleLabel.Text = message.Title;
            titleLabel.AccessibleName = message.Title;
            body.Text = message.Body;
            body.AccessibleName = message.Title;
            footer.RowCount = actionRows;
            footer.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            footer.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            for (int i = 0; i < actionRows; i++) footer.RowStyles.Add(new RowStyle(SizeType.Percent, 100f / actionRows));
            for (int i = 0; i < actions.Length; i++)
            {
                var action = actions[i];
                var button = new FlatButton { Text = action.Label, AccessibleName = action.Label, Primary = action.Primary,
                    AutoSize = false, Dock = DockStyle.Fill, Margin = new Padding(3), TabIndex = i };
                button.Click += (_, _) =>
                {
                    if (IsDisposed || Disposing || invokingAction) return;
                    invokingAction = true;
                    try
                    {
                        if (action.CloseOnInvoke)
                        {
                            Close();
                            // A host may cancel closing. Do not execute a
                            // destructive action while dismissal is refused.
                            if (!IsDisposed && Visible) return;
                        }
                        action.Invoke();
                    }
                    finally { invokingAction = false; }
                };
                footer.Controls.Add(button, i % 2, i / 2);
            }
            close.Margin = new Padding(3);
            close.TabIndex = actions.Length;
            close.Click += (_, _) => Close();
            footer.Controls.Add(close, actions.Length % 2, actions.Length / 2);
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 34));
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 34));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 38 * actionRows));
            layout.Controls.Add(header, 0, 0);
            layout.Controls.Add(titleLabel, 0, 1);
            layout.Controls.Add(body, 0, 2);
            layout.Controls.Add(footer, 0, 3);
            Controls.Add(layout);
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            Bounds = Place(screen.WorkingArea, new Size(420, 180 + 38 * actionRows), 8);
            live = OpsisLive.Bind(this, ApplyTheme);
        }

        // Initial presentation does not steal focus. The user can still
        // activate the window and navigate its native buttons with the keyboard.
        protected override bool ShowWithoutActivation => true;
        protected override CreateParams CreateParams
        {
            get
            {
                var cp = base.CreateParams;
                cp.ExStyle |= 0x80; // WS_EX_TOOLWINDOW
                return cp;
            }
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            if (keyData == Keys.Escape) { Close(); return true; }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            PositionWindow();
        }

        protected override void OnDpiChanged(DpiChangedEventArgs e)
        {
            base.OnDpiChanged(e);
            PositionWindow();
        }

        private void PositionWindow()
        {
            var scale = DeviceDpi / 96f;
            Bounds = Place(screen.WorkingArea,
                new Size((int)Math.Round(420 * scale), (int)Math.Round((180 + 38 * actionRows) * scale)),
                (int)Math.Round(8 * scale));
        }

        private void ApplyTheme()
        {
            RightToLeft = System.Globalization.CultureInfo.GetCultureInfo(OpsisStrings.Language).TextInfo.IsRightToLeft
                ? RightToLeft.Yes : RightToLeft.No;
            var theme = OpsisTheme.Current;
            bool high = OpsisTokens.HighContrast;
            var surface = high ? SystemColors.Window : theme.Surface;
            var fore = high ? SystemColors.WindowText : FlatDraw.ReadableForeground(theme.Text, surface);
            BackColor = layout.BackColor = footer.BackColor = body.BackColor = surface;
            appLabel.ForeColor = titleLabel.ForeColor = body.ForeColor = fore;
            close.Text = close.AccessibleName = OpsisStrings.T("ui.close");
            var old = titleFont;
            titleFont = new Font(Font, FontStyle.Bold);
            titleLabel.Font = titleFont;
            old?.Dispose();
            Invalidate(true);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            var theme = OpsisTheme.Current;
            var accent = OpsisTokens.HighContrast ? SystemColors.WindowText : message.Severity switch
            {
                NotificationSeverity.Warning => Color.FromArgb(240, 170, 50),
                NotificationSeverity.Error => Color.FromArgb(235, 90, 90),
                _ => theme.Accent
            };
            using var brush = new SolidBrush(accent);
            using var pen = new Pen(OpsisTokens.HighContrast ? SystemColors.WindowText : theme.Border);
            int edge = Math.Max(2, (int)Math.Round(4 * DeviceDpi / 96f));
            e.Graphics.FillRectangle(brush, RightToLeft == RightToLeft.Yes ? Width - edge : 0, 0, edge, Height);
            e.Graphics.DrawRectangle(pen, 0, 0, Math.Max(0, Width - 1), Math.Max(0, Height - 1));
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) live?.Dispose();
            base.Dispose(disposing);
            if (disposing) { titleFont?.Dispose(); artwork?.Dispose(); }
        }
    }
}
