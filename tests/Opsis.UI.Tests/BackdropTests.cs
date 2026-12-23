using Xunit;

namespace Opsis.UI.Tests;

/// <summary>A control under a transparent parent shows what is behind that parent, not the theme background.</summary>
[Collection("ui")]
public class BackdropTests
{
    private sealed class Red : Panel
    {
        protected override void OnPaintBackground(PaintEventArgs e) => e.Graphics.Clear(Color.Red);
    }

    private static Color Corner(Panel outer)
    {
        var row = new Panel { Dock = DockStyle.Fill, BackColor = Color.Transparent };
        var slider = new FlatSlider { Location = new Point(20, 18), Size = new Size(150, 24) };
        row.Controls.Add(slider);
        outer.Controls.Add(row);
        using var form = Sta.Host(outer);
        using var bmp = Sta.Render(outer);
        return bmp.GetPixel(21, 19);
    }

    [Fact]
    public void TransparentParentShowsTheOpaqueAncestorColour() => Sta.Run(() =>
    {
        var pixel = Corner(new Panel { Size = new Size(240, 60), BackColor = Color.White });
        Assert.Equal(Color.White.ToArgb(), pixel.ToArgb());
    });

    [Fact]
    public void TransparentParentShowsWhatTheAncestorPaints() => Sta.Run(() =>
    {
        if (!Application.RenderWithVisualStyles) Application.EnableVisualStyles();
        var pixel = Corner(new Red { Size = new Size(240, 60), BackColor = Color.White });
        Assert.Equal(Color.Red.ToArgb(), pixel.ToArgb());
    });

    [Fact]
    public void TransparentParentShowsTheAncestorWithoutVisualStylesToo() => Sta.Run(() =>
    {
        var before = Application.VisualStyleState;
        Application.VisualStyleState = System.Windows.Forms.VisualStyles.VisualStyleState.NoneEnabled;
        try
        {
            Assert.False(Application.RenderWithVisualStyles);
            var pixel = Corner(new Red { Size = new Size(240, 60), BackColor = Color.White });
            Assert.Equal(Color.Red.ToArgb(), pixel.ToArgb());
        }
        finally { Application.VisualStyleState = before; }
    });
}
