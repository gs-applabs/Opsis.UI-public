namespace Opsis.UI;

/// <summary>
/// A scrolling page that stays where the user scrolled it. A plain WinForms <c>Panel</c> with <c>AutoScroll</c> jumps back to the TOP ("auto scroll up")
/// when the layout of its content changes (an auto-sized label gets another text, a card grows or shrinks, a row is shown or hidden) and scrolls to a
/// child that merely got the focus. This panel keeps the scroll position across layouts and does not follow the focus; the mouse wheel and the scroll
/// bar work as usual. Use it for every page / window that has live content.
/// </summary>
public class StableScrollPanel : Panel
{
    private Point wanted;
    private bool restoring;

    public StableScrollPanel()
    {
        AutoScroll = true;
        DoubleBuffered = true;
    }

    /// <summary>The position the user scrolled to (positive numbers, like <c>-AutoScrollPosition</c>).</summary>
    public Point ScrollOffset => new(-AutoScrollPosition.X, -AutoScrollPosition.Y);

    /// <summary>Scrolls to a position and remembers it as the one to keep.</summary>
    public void ScrollTo(int x, int y)
    {
        AutoScrollPosition = new Point(x, y);
        wanted = ScrollOffset;
    }

    protected override void OnScroll(ScrollEventArgs se)
    {
        base.OnScroll(se);
        if (!restoring) wanted = ScrollOffset;     // a real scroll by the user (bar, wheel, keys): this is the position to keep
    }

    protected override void OnMouseWheel(MouseEventArgs e)
    {
        base.OnMouseWheel(e);
        if (!restoring) wanted = ScrollOffset;
    }

    protected override void OnLayout(LayoutEventArgs levent)
    {
        base.OnLayout(levent);
        // After a layout the position may have snapped to the top; put it back to what the user chose (the framework clamps it to the new content size).
        if (restoring || !IsHandleCreated) return;
        if (wanted != Point.Empty && ScrollOffset != wanted)
        {
            restoring = true;
            try { AutoScrollPosition = wanted; }
            finally { restoring = false; }
        }
    }

    /// <summary>The standard behaviour scrolls the page to the child that got the focus; here the page stays where it is.</summary>
    protected override Point ScrollToControl(Control activeControl) => AutoScrollPosition;   // not DisplayRectangle.Location: that one includes the padding of the page
}
