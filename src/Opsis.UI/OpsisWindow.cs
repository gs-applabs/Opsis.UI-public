// DECOMPILED RECONSTRUCTION (ILSpy 11.2) of the OpsisWindow chrome that shipped in the Opsis 2.8.0.2500 Opsis.UI.dll (no original source existed). Behaviour is the same; formatting/comments are not original.
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Opsis.UI;

public class OpsisWindow : Form
{
	private ChromeHit hover;

	private bool useBackdrop;

	public bool UseBackdrop
	{
		get
		{
			return useBackdrop;
		}
		set
		{
			if (useBackdrop == value)
			{
				return;
			}
			useBackdrop = value;
			if (IsHandleCreated)
			{
				if (value)
				{
					GlassManager.Attach(this);
					return;
				}
				GlassManager.Detach(this);
				GlassBackdrop.Apply(this, GlassState.Resolve(new GlassSettings
				{
					Mode = "Solid"
				}), OpsisTheme.Current.IsDark);
			}
		}
	}

	public OpsisWindow()
	{
		FormBorderStyle = FormBorderStyle.None;
		SetStyle(ControlStyles.UserPaint | ControlStyles.ResizeRedraw | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, value: true);
		Padding = new Padding(1, 36, 1, 1);
		OpsisTheme.Changed += OnTheme;
	}

	protected override void OnHandleCreated(EventArgs e)
	{
		base.OnHandleCreated(e);
		try
		{
			int value = 2;
			DwmSetWindowAttribute(Handle, 33, ref value, 4);
		}
		catch (Exception ex) when (ex is DllNotFoundException || ex is EntryPointNotFoundException)
		{
		}
		if (useBackdrop)
		{
			GlassManager.Attach(this);
		}
	}

	protected override void OnResize(EventArgs e)
	{
		base.OnResize(e);
		if (WindowState == FormWindowState.Maximized)
		{
			MaximizedBounds = Screen.FromControl(this).WorkingArea;
		}
	}

	protected override void WndProc(ref Message m)
	{
		if (m.Msg == 132)
		{
			long num = m.LParam;
			Point p = PointToClient(new Point((short)num, (short)(num >> 16)));
			m.Result = OpsisWindowChrome.HitTest(Size, p, WindowState == FormWindowState.Maximized) switch
			{
				ChromeHit.Caption => 2, 
				ChromeHit.Left => 10, 
				ChromeHit.Right => 11, 
				ChromeHit.Top => 12, 
				ChromeHit.Bottom => 15, 
				ChromeHit.TopLeft => 13, 
				ChromeHit.TopRight => 14, 
				ChromeHit.BottomLeft => 16, 
				ChromeHit.BottomRight => 17, 
				_ => 1, 
			};
		}
		else
		{
			base.WndProc(ref m);
		}
	}

	protected override void OnMouseMove(MouseEventArgs e)
	{
		base.OnMouseMove(e);
		ChromeHit chromeHit = OpsisWindowChrome.HitTest(Size, e.Location, WindowState == FormWindowState.Maximized);
		if (chromeHit != hover)
		{
			hover = chromeHit;
			Invalidate(new Rectangle(0, 0, Width, 36));
		}
	}

	protected override void OnMouseLeave(EventArgs e)
	{
		base.OnMouseLeave(e);
		if (hover != ChromeHit.Client)
		{
			hover = ChromeHit.Client;
			Invalidate(new Rectangle(0, 0, Width, 36));
		}
	}

	protected override void OnMouseUp(MouseEventArgs e)
	{
		base.OnMouseUp(e);
		if (e.Button != MouseButtons.Left)
		{
			return;
		}
		switch (OpsisWindowChrome.HitTest(Size, e.Location, WindowState == FormWindowState.Maximized))
		{
		case ChromeHit.Close:
			Close();
			break;
		case ChromeHit.Minimize:
			WindowState = FormWindowState.Minimized;
			break;
		case ChromeHit.Maximize:
			if (MaximizeBox)
			{
				WindowState = ((WindowState != FormWindowState.Maximized) ? FormWindowState.Maximized : FormWindowState.Normal);
			}
			break;
		}
	}

	protected override void OnPaint(PaintEventArgs e)
	{
		IOpsisTheme current = OpsisTheme.Current;
		Graphics graphics = e.Graphics;
		graphics.Clear((useBackdrop && GlassManager.State.Active && GlassManager.State.Backdrop != BackdropKind.None) ? Color.Black : current.Background);
		using (SolidBrush brush = new SolidBrush(current.Surface))
		{
			graphics.FillRectangle(brush, 0, 0, Width, 36);
		}
		using (Pen pen = new Pen(current.Border))
		{
			graphics.DrawLine(pen, 0, 35, Width, 35);
			graphics.DrawRectangle(pen, 0, 0, Width - 1, Height - 1);
		}
		int num = 12;
		if (Icon != null)
		{
			graphics.DrawIcon(Icon, new Rectangle(num, 9, 18, 18));
			num += 26;
		}
		TextRenderer.DrawText(graphics, Text, Font, new Rectangle(num, 0, Math.Max(10, Width - num - 138 - 8), 36), current.Text, TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix | TextFormatFlags.VerticalCenter);
		DrawButton(graphics, OpsisWindowChrome.MinimizeButton(Size), ChromeHit.Minimize, current);
		if (MaximizeBox)
		{
			DrawButton(graphics, OpsisWindowChrome.MaximizeButton(Size), ChromeHit.Maximize, current);
		}
		DrawButton(graphics, OpsisWindowChrome.CloseButton(Size), ChromeHit.Close, current);
	}

	private void DrawButton(Graphics g, Rectangle r, ChromeHit kind, IOpsisTheme t)
	{
		bool flag = hover == kind;
		if (flag)
		{
			using SolidBrush brush = new SolidBrush((kind == ChromeHit.Close) ? Color.FromArgb(232, 17, 35) : t.SurfaceHover);
			g.FillRectangle(brush, r);
		}
		using Pen pen = new Pen((flag && kind == ChromeHit.Close) ? Color.White : t.Text, 1.2f);
		int num = r.X + r.Width / 2;
		int num2 = r.Y + r.Height / 2;
		switch (kind)
		{
		case ChromeHit.Minimize:
			g.DrawLine(pen, num - 5, num2, num + 5, num2);
			break;
		case ChromeHit.Maximize:
			if (WindowState == FormWindowState.Maximized)
			{
				g.DrawRectangle(pen, num - 5, num2 - 3, 7, 7);
				g.DrawLines(pen, new Point[3]
				{
					new Point(num - 3, num2 - 5),
					new Point(num + 5, num2 - 5),
					new Point(num + 5, num2 + 3)
				});
			}
			else
			{
				g.DrawRectangle(pen, num - 5, num2 - 5, 10, 10);
			}
			break;
		default:
			g.DrawLine(pen, num - 5, num2 - 5, num + 5, num2 + 5);
			g.DrawLine(pen, num + 5, num2 - 5, num - 5, num2 + 5);
			break;
		}
	}

	private void OnTheme()
	{
		if (IsDisposed)
		{
			return;
		}
		if (InvokeRequired)
		{
			try
			{
				BeginInvoke(Invalidate);
				return;
			}
			catch (InvalidOperationException)
			{
				return;
			}
		}
		Invalidate();
	}

	protected override void Dispose(bool disposing)
	{
		if (disposing)
		{
			OpsisTheme.Changed -= OnTheme;
		}
		base.Dispose(disposing);
	}

	[DllImport("dwmapi.dll")]
	private static extern int DwmSetWindowAttribute(nint hwnd, int attr, ref int value, int size);
}
