using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// The GearWin "CardStyle": a rounded surface with a border that lifts 2 px and grows a soft shadow while the mouse (or the keyboard focus, when
/// <see cref="Clickable"/>) is on it, in about 150 ms. Children are laid out inside <see cref="Control.DisplayRectangle"/> (the body without the shadow room) and
/// move with the body. Honours "reduce motion" / Windows animations off (no movement, instant colour) and High Contrast (no shadow, the border turns into a
/// 2 px accent outline instead of a lift). Double buffered; the animation runs on the shared timer of <see cref="OpsisMotion"/>.
/// </summary>
public class HoverCard : Panel, IScaledControl
{
    private readonly Tween lift = new();
    private bool hot;
    private int appliedOffset;
    private bool clickable;
    private int cardPadding = OpsisTokens.CardPadding;
    private IDisposable? live;

    public HoverCard()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        lift.Changed = OnLiftChanged;
        UpdatePadding();
        live = OpsisLive.Bind(this, Invalidate, language: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    /// <summary>0 = at rest, 1 = fully lifted (animated).</summary>
    public float LiftAmount => lift.Value;

    /// <summary>True while the pointer (or keyboard focus on a clickable card) is on the card.</summary>
    public bool IsHot => hot;

    /// <summary>The card padding in 96-DPI pixels (token default 16). The shadow room is added on top of it.</summary>
    public int CardPadding
    {
        get => cardPadding;
        set { cardPadding = Math.Max(0, value); UpdatePadding(); }
    }

    /// <summary>A clickable card takes keyboard focus (Tab), shows the focus ring, lifts on focus and raises <see cref="Control.Click"/> on Enter / Space.</summary>
    public bool Clickable
    {
        get => clickable;
        set
        {
            if (clickable == value) return;
            clickable = value;
            SetStyle(ControlStyles.Selectable, value);
            TabStop = value;
            Cursor = value ? Cursors.Hand : Cursors.Default;
            Invalidate();
        }
    }

    /// <summary>Room kept around the body for the shadow, in device pixels.</summary>
    public int ShadowInset => OpsisTokens.Px(OpsisTokens.ShadowInsetPx, ScaleFactor);

    /// <summary>The visible card (border box) at rest, i.e. the client area without the shadow room.</summary>
    public Rectangle BodyBounds
    {
        get
        {
            var i = ShadowInset;
            return new Rectangle(i, i, Math.Max(1, Width - 2 * i - 1), Math.Max(1, Height - 2 * i - 1));
        }
    }

    /// <summary>Current vertical offset of the body in device pixels (0 at rest, -2 x scale when lifted).</summary>
    public int LiftOffset => -(int)Math.Round(lift.Value * OpsisTokens.LiftPx * ScaleFactor);

    private void UpdatePadding()
    {
        var p = ShadowInset + OpsisTokens.Px(cardPadding, ScaleFactor);
        Padding = new Padding(p);
    }

    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); UpdatePadding(); }

    protected override void OnDpiChangedAfterParent(EventArgs e) { base.OnDpiChangedAfterParent(e); UpdatePadding(); }

    // ---- hover tracking (children cover the card, so the pointer is tested against the card rectangle) ----
    protected override void OnControlAdded(ControlEventArgs e)
    {
        base.OnControlAdded(e);
        Hook(e.Control!);
    }

    private void Hook(Control c)
    {
        c.MouseEnter += ChildMouse;
        c.MouseLeave += ChildMouse;
        c.ControlAdded += (_, a) => Hook(a.Control!);
        foreach (Control inner in c.Controls) Hook(inner);
    }

    private void ChildMouse(object? sender, EventArgs e) => RefreshHot();

    protected override void OnMouseEnter(EventArgs e) { base.OnMouseEnter(e); RefreshHot(); }
    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); RefreshHot(); }
    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); if (clickable) SetHot(true); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); RefreshHot(); Invalidate(); }

    private void RefreshHot()
    {
        if (IsDisposed || !IsHandleCreated) return;
        var inside = ClientRectangle.Contains(PointToClient(Cursor.Position)) && Enabled;
        SetHot(inside || (clickable && Focused && ShowFocusCues));
    }

    /// <summary>Sets the hot state directly (also what the pointer events call). Public for tests and for apps that drive a card from outside.</summary>
    public void SetHot(bool value)
    {
        if (hot == value) return;
        hot = value;
        lift.To(value ? 1f : 0f, OpsisTokens.DurationHover);
    }

    private void OnLiftChanged()
    {
        if (IsDisposed) return;
        var want = OpsisTokens.HighContrast ? 0 : LiftOffset;
        var delta = want - appliedOffset;
        if (delta != 0)
        {
            SuspendLayout();
            foreach (Control c in Controls) c.Top += delta;
            appliedOffset = want;
            ResumeLayout(false);
        }
        Invalidate();
    }

    protected override void OnLayout(LayoutEventArgs levent)
    {
        base.OnLayout(levent);
        appliedOffset = 0; // a layout pass puts the children at their rest position
        if (lift.Value > 0 && !OpsisTokens.HighContrast)
        {
            var want = LiftOffset;
            foreach (Control c in Controls) c.Top += want;
            appliedOffset = want;
        }
    }

    protected override bool IsInputKey(Keys keyData) => clickable && (keyData is Keys.Enter or Keys.Space) || base.IsInputKey(keyData);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (clickable && e.KeyCode is Keys.Enter or Keys.Space) { OnClick(EventArgs.Empty); e.Handled = true; }
    }

    // ---- painting ----
    /// <summary>Alpha (0-255) of the shadow at a given lift value. Zero when there is no lift, in High Contrast or with shadows disabled by the effects policy.</summary>
    public static int ShadowAlpha(float liftValue, bool highContrast) => highContrast ? 0 : (int)Math.Round(Math.Clamp(liftValue, 0f, 1f) * OpsisTokens.ShadowOpacity * 255);

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        var s = ScaleFactor;
        var hc = OpsisTokens.HighContrast;
        g.Clear(FlatDraw.Backdrop(this));
        g.SmoothingMode = SmoothingMode.AntiAlias;

        var body = BodyBounds;
        body.Offset(0, hc ? 0 : LiftOffset);
        var radius = FlatDraw.Radius(OpsisTokens.Px(OpsisTokens.RadiusCard, s), s);

        var alpha = ShadowAlpha(lift.Value, hc);
        if (alpha > 0)
        {
            const int layers = 6;
            var blur = OpsisTokens.Px(OpsisTokens.ShadowBlurPx, s);
            var depth = OpsisTokens.Px(OpsisTokens.ShadowDepthPx, s);
            for (var i = layers; i >= 1; i--)
            {
                var grow = blur * i / layers;
                var r = new Rectangle(body.X - grow / 2, body.Y + depth - grow / 3, body.Width + grow, body.Height + grow);
                using var path = FlatDraw.Rounded(r, radius + grow / 2);
                var a = Math.Clamp(alpha * (layers - i + 1) / (layers * 3), 0, 255);
                using var brush = new SolidBrush(Color.FromArgb(a, 0, 0, 0));
                g.FillPath(brush, path);
            }
        }

        using (var path = FlatDraw.Rounded(body, radius))
        {
            using (var fill = new SolidBrush(t.Surface)) g.FillPath(fill, path);
            var borderColor = hc && hot ? t.Accent : hot ? FlatDraw.Blend(t.Border, t.Accent, 0.35f * lift.Value) : t.Border;
            var width = hc ? (hot ? 2f * s : 1f * s) : Math.Max(1f, s);
            using var pen = new Pen(borderColor, width);
            g.DrawPath(pen, path);
            FlatDraw.GlassRim(g, path, body);
        }

        if (clickable && Focused && ShowFocusCues) FlatDraw.FocusRing(g, body, radius);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { lift.Stop(); live?.Dispose(); }
        base.Dispose(disposing);
    }
}
