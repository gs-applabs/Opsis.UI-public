namespace Opsis.UI;

/// <summary>Opt-in theme adapter for the native DataGridView. Preserves columns, data source,
/// selection, editing, scrolling and cell-specific formatting. No owner drawing or polling.</summary>
public static class OpsisDataGrid
{
    /// <summary>Apply the current palette; call from the grid's UI thread.</summary>
    public static void Apply(DataGridView grid)
    {
        ArgumentNullException.ThrowIfNull(grid);
        if (grid.IsDisposed) return;
        var t = OpsisTheme.Current;
        var hc = OpsisTokens.HighContrast;
        var background = hc ? SystemColors.Window : t.Background;
        var surface = hc ? SystemColors.Window : t.Surface;
        var text = hc ? SystemColors.WindowText : t.Text;
        var selected = hc ? SystemColors.Highlight : t.Accent;
        var onSelected = hc ? SystemColors.HighlightText :
            Contrast.Ratio(Color.Black, selected) >= Contrast.Ratio(Color.White, selected) ? Color.Black : Color.White;
        grid.BackgroundColor = background;
        grid.GridColor = hc ? SystemColors.WindowText : t.Border;
        grid.EnableHeadersVisualStyles = false;
        void Style(DataGridViewCellStyle style, Color back)
        {
            style.BackColor = back;
            style.ForeColor = text;
            style.SelectionBackColor = selected;
            style.SelectionForeColor = onSelected;
        }
        Style(grid.DefaultCellStyle, surface);
        Style(grid.AlternatingRowsDefaultCellStyle, hc ? surface : FlatDraw.Blend(surface, background, .30));
        Style(grid.ColumnHeadersDefaultCellStyle, background);
        Style(grid.RowHeadersDefaultCellStyle, background);
        grid.Invalidate();
    }

    /// <summary>Call once per grid; dispose the binding when no longer desired.</summary>
    public static IDisposable Bind(DataGridView grid) =>
        OpsisLive.Bind(grid, () => Apply(grid), language: false);
}
