using Xunit;

namespace Opsis.UI.Tests;

[Collection("ui")]
public sealed class SignatureControlsTests
{
    [Fact]
    public void NativeGridThemePreservesColumnsAndData()
    {
        Sta.Run(() =>
        {
            var original = OpsisTheme.Current;
            try
            {
                OpsisTheme.Use(OpsisThemes.SignatureGlass);
                using var grid = new DataGridView { AllowUserToAddRows = false };
                grid.Columns.Add("name", "Name");
                grid.Rows.Add("Example");
                using var binding = OpsisDataGrid.Bind(grid);
                Assert.Equal("Example", grid.Rows[0].Cells[0].Value);
                Assert.Equal("name", grid.Columns[0].Name);
                Assert.True(Contrast.Ratio(grid.DefaultCellStyle.SelectionForeColor,
                    grid.DefaultCellStyle.SelectionBackColor) >= 4.5);
                OpsisTheme.Use(OpsisPalette.Light);
                Assert.Equal(1, grid.Rows.Count);
                Assert.Equal("Example", grid.Rows[0].Cells[0].Value);
            }
            finally { OpsisTheme.Use(original); }
        });
    }

    [Fact]
    public void SplashReportsOnlyHostSuppliedProgressAndDoesNotOwnLogo()
    {
        Sta.Run(() =>
        {
            using var logo = new Bitmap(48, 48);
            using (var splash = new OpsisSplash("Opsis", "3.0", logo))
            {
                Assert.False(splash.ShowInTaskbar);
                Assert.False(splash.TopMost);
                Assert.Null(splash.Progress);
                splash.Report("Loading", .42);
                Assert.Equal(.42, splash.Progress!.Value);
                Assert.Contains("Loading", splash.AccessibleDescription);
                splash.Report("Done", 2);
                Assert.Equal(1d, splash.Progress!.Value);
                splash.Report("Working", double.NaN);
                Assert.Null(splash.Progress);
                using var bitmap = new Bitmap(splash.Width, splash.Height);
                splash.DrawToBitmap(bitmap, new Rectangle(Point.Empty, bitmap.Size));
            }
            Assert.Equal(48, logo.Width);
        });
    }
}
