// DECOMPILED RECONSTRUCTION (ILSpy 11.2) of the OpsisWindow chrome that shipped in the Opsis 2.8.0.2500 Opsis.UI.dll (no original source existed). Behaviour is the same; formatting/comments are not original.
using System.Drawing;

namespace Opsis.UI;

public static class OpsisWindowChrome
{
	public const int TitleHeight = 36;

	public const int ButtonWidth = 46;

	public const int ResizeBorder = 6;

	public static Rectangle CloseButton(Size size)
	{
		return new Rectangle(size.Width - 46, 0, 46, 36);
	}

	public static Rectangle MaximizeButton(Size size)
	{
		return new Rectangle(size.Width - 92, 0, 46, 36);
	}

	public static Rectangle MinimizeButton(Size size)
	{
		return new Rectangle(size.Width - 138, 0, 46, 36);
	}

	public static ChromeHit HitTest(Size size, Point p, bool maximized, bool resizable = true)
	{
		if (p.X < 0 || p.Y < 0 || p.X >= size.Width || p.Y >= size.Height)
		{
			return ChromeHit.Client;
		}
		if (resizable && !maximized)
		{
			bool flag = p.X < 6;
			bool flag2 = p.X >= size.Width - 6;
			bool flag3 = p.Y < 6;
			bool flag4 = p.Y >= size.Height - 6;
			if (flag3 & flag)
			{
				return ChromeHit.TopLeft;
			}
			if (flag3 & flag2)
			{
				return ChromeHit.TopRight;
			}
			if (flag4 & flag)
			{
				return ChromeHit.BottomLeft;
			}
			if (flag4 & flag2)
			{
				return ChromeHit.BottomRight;
			}
			if (flag)
			{
				return ChromeHit.Left;
			}
			if (flag2)
			{
				return ChromeHit.Right;
			}
			if (flag3)
			{
				return ChromeHit.Top;
			}
			if (flag4)
			{
				return ChromeHit.Bottom;
			}
		}
		if (p.Y < 36)
		{
			if (CloseButton(size).Contains(p))
			{
				return ChromeHit.Close;
			}
			if (MaximizeButton(size).Contains(p))
			{
				return ChromeHit.Maximize;
			}
			if (MinimizeButton(size).Contains(p))
			{
				return ChromeHit.Minimize;
			}
			return ChromeHit.Caption;
		}
		return ChromeHit.Client;
	}
}
