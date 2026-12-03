using Xunit;

namespace Opsis.UI.Tests;

public sealed class OpsisWindowPresenceTests
{
    [Fact]
    public void WindowChromeTypesOfTheAppsExist()
    {
        Assert.True(typeof(System.Windows.Forms.Form).IsAssignableFrom(typeof(OpsisWindow)));
        Assert.True(typeof(ChromeHit).IsEnum);
        Assert.NotNull(typeof(OpsisWindowChrome));
    }
}
