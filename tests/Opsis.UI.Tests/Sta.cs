using System.Runtime.InteropServices;

namespace Opsis.UI.Tests;

/// <summary>Runs WinForms code on its own STA thread (xunit threads are MTA) and keeps the test windows invisible and off-screen.</summary>
internal static class Sta
{
    public static void Run(Action action)
    {
        Exception? error = null;
        var thread = new Thread(() =>
        {
            try { action(); }
            catch (Exception ex) { error = ex; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (error is not null) throw new AggregateException(error);
    }

    /// <summary>A form far outside the screen, with the handle created so Focus(), key messages and painting work.</summary>
    public static Form Host(params Control[] controls)
    {
        var form = new Form
        {
            StartPosition = FormStartPosition.Manual, Location = new Point(-32000, -32000), Size = new Size(500, 300),
            ShowInTaskbar = false, FormBorderStyle = FormBorderStyle.None, BackColor = Color.FromArgb(10, 20, 30)
        };
        foreach (var c in controls) form.Controls.Add(c);
        form.Show();
        form.CreateControl();
        foreach (var c in controls) c.CreateControl();
        Application.DoEvents();
        return form;
    }

    public static Bitmap Render(Control c)
    {
        var bmp = new Bitmap(Math.Max(1, c.Width), Math.Max(1, c.Height));
        c.DrawToBitmap(bmp, new Rectangle(0, 0, c.Width, c.Height));
        return bmp;
    }

    [DllImport("user32.dll")] private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

    public static void Key(Control c, Keys key)
    {
        SendMessage(c.Handle, 0x0100, (IntPtr)(int)key, IntPtr.Zero);          // WM_KEYDOWN
        SendMessage(c.Handle, 0x0101, (IntPtr)(int)key, (IntPtr)unchecked((int)0xC0000001)); // WM_KEYUP
    }
}
