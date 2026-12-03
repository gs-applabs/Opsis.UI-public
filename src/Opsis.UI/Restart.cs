using System.Diagnostics;

namespace Opsis.UI;

/// <summary>
/// "This change needs a restart" for every app (plan 0B.2): a setting calls <see cref="Require"/>, the settings page shows
/// <see cref="RestartPrompt.AskIfPending"/>, and on "Restart now" the app is started again automatically. Prefer applying live; use this only when it cannot.
/// </summary>
public static class RestartCoordinator
{
    private static readonly List<string> Reasons = new();
    private static readonly object Gate = new();

    /// <summary>For tests: replaces the process launch.</summary>
    public static Action<ProcessStartInfo>? Launcher { get; set; }

    public static event Action? Changed;

    /// <summary>Remembers that a setting needs a restart. <paramref name="reason"/> is shown in the pop-up (a translated name of the setting); the same reason is kept once.</summary>
    public static void Require(string reason)
    {
        lock (Gate) { if (!Reasons.Contains(reason)) Reasons.Add(reason); }
        Changed?.Invoke();
    }

    public static bool HasPending { get { lock (Gate) return Reasons.Count > 0; } }

    public static IReadOnlyList<string> Pending { get { lock (Gate) return Reasons.ToArray(); } }

    public static void Clear()
    {
        lock (Gate) Reasons.Clear();
        Changed?.Invoke();
    }

    /// <summary>
    /// Starts the same program again after a short delay (so a single-instance mutex is free) and then calls <paramref name="exitApp"/>
    /// (default <see cref="Application.Exit()"/>). The caller's own shutdown (save, stop plugins) runs inside <paramref name="exitApp"/>.
    /// </summary>
    public static bool Restart(Action? exitApp = null, string? arguments = null)
    {
        var exe = Environment.ProcessPath;
        if (string.IsNullOrEmpty(exe)) return false;
        var psi = BuildLaunch(exe, arguments);
        try
        {
            if (Launcher is { } launch) launch(psi); else Process.Start(psi);
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.ComponentModel.Win32Exception) { return false; }
        Clear();
        (exitApp ?? Application.Exit)();
        return true;
    }

    /// <summary>The command that waits ~2 s and starts the program (cmd + ping: no PowerShell).</summary>
    public static ProcessStartInfo BuildLaunch(string exe, string? arguments)
    {
        var args = string.IsNullOrWhiteSpace(arguments) ? "" : " " + arguments;
        return new ProcessStartInfo
        {
            FileName = "cmd.exe",
            Arguments = $"/c ping -n 3 127.0.0.1 >nul & start \"\" \"{exe}\"{args}",
            UseShellExecute = false,
            CreateNoWindow = true,
            WindowStyle = ProcessWindowStyle.Hidden
        };
    }
}

/// <summary>The themed "Restart now / Later" pop-up (keys <c>ui.restartNeeded</c>, <c>ui.restart.*</c>).</summary>
public static class RestartPrompt
{
    /// <summary>For tests: answers the dialog without showing it (true = restart now).</summary>
    public static Func<IReadOnlyList<string>, bool>? Answer { get; set; }

    /// <summary>Shows the pop-up when something is pending; on "Restart now" restarts the app. Returns true when a restart was started.</summary>
    public static bool AskIfPending(IWin32Window? owner = null, Action? exitApp = null)
    {
        var pending = RestartCoordinator.Pending;
        if (pending.Count == 0) return false;
        var now = Answer is { } answer ? answer(pending) : Show(owner, pending);
        return now && RestartCoordinator.Restart(exitApp);
    }

    private static bool Show(IWin32Window? owner, IReadOnlyList<string> reasons)
    {
        var t = OpsisTheme.Current;
        using var form = new Form
        {
            Text = OpsisStrings.T("ui.restartNeeded"),
            FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false, ShowInTaskbar = false,
            StartPosition = owner is null ? FormStartPosition.CenterScreen : FormStartPosition.CenterParent,
            BackColor = t.Background, ForeColor = t.Text, Font = new Font("Segoe UI", 9.5f), AutoScaleMode = AutoScaleMode.Dpi,
            ClientSize = new Size(440, 190)
        };
        var body = OpsisStrings.T("ui.restart.message") + (reasons.Count > 0 ? "\n\n• " + string.Join("\n• ", reasons) : "");
        var label = new Label { Text = body, Left = 16, Top = 16, Width = 408, Height = 110, ForeColor = t.Text, BackColor = t.Background, AutoEllipsis = true };
        var now = new FlatButton { AutoSize = false, Height = 34, Text = OpsisStrings.T("ui.restart.now"), Left = 16, Top = 140, Width = 190, DialogResult = DialogResult.Yes };
        var later = new FlatButton { AutoSize = false, Height = 34, Text = OpsisStrings.T("ui.later"), Left = 234, Top = 140, Width = 190, DialogResult = DialogResult.No };
        form.Controls.AddRange(new Control[] { label, now, later });
        form.AcceptButton = now;
        form.CancelButton = later;
        return (owner is null ? form.ShowDialog() : form.ShowDialog(owner)) == DialogResult.Yes;
    }
}
