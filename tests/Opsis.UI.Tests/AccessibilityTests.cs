using Xunit;

namespace Opsis.UI.Tests;

/// <summary>A screen reader learns what each custom-painted control is, what it holds and which item is selected.</summary>
[Collection("ui")]
public class AccessibilityTests
{
    private static AccessibleObject Of(Control c) { Sta.Host(c); return c.AccessibilityObject; }

    [Fact]
    public void SearchBoxHasAName() => Sta.Run(() => Assert.Equal(OpsisStrings.T("ui.searchPlaceholder"), Of(new SettingsSearchBox()).Name));

    [Fact]
    public void RangeControlsReportRoleAndValue() => Sta.Run(() =>
    {
        var slider = new FlatSlider { Minimum = 0, Maximum = 100, Value = 40 };
        var a = Of(slider);
        Assert.Equal(AccessibleRole.Slider, a.Role);
        Assert.Equal("40", a.Value);
        a.Value = "70";
        Assert.Equal(70, slider.Value);
        slider.Enabled = false;
        a.Value = "10";
        Assert.Equal(70, slider.Value);

        var bar = Of(new FlatScrollBar { Maximum = 100, LargeChange = 10, Value = 5 });
        Assert.Equal((AccessibleRole.ScrollBar, "5"), (bar.Role, bar.Value));

        var progress = new FlatProgress { Value = 25 };
        var p = Of(progress);
        Assert.Equal((AccessibleRole.ProgressBar, "25%"), (p.Role, p.Value));
    });

    [Fact]
    public void ComboReportsItsSelection() => Sta.Run(() =>
    {
        var combo = new FlatComboBox();
        combo.SetItems(["Alpha", "Beta"], "Beta");
        var a = Of(combo);
        Assert.Equal((AccessibleRole.ComboBox, "Beta"), (a.Role, a.Value));
        a.Value = "Alpha";
        Assert.Equal(0, combo.SelectedIndex);
    });

    [Fact]
    public void ListsAndStripsExposeTheirItems() => Sta.Run(() =>
    {
        var list = new FlatList();
        list.SetItems(["One", "Two"], 0);
        var tabs = new FlatTabs { Width = 300 };
        tabs.SetTabs(["One", "Two"]);
        var pills = new PillNav { Width = 300 };
        pills.SetItems(["One", "Two"]);

        foreach (var (control, role, itemRole, selected) in new (Control, AccessibleRole, AccessibleRole, Func<int>)[]
        {
            (list, AccessibleRole.List, AccessibleRole.ListItem, () => list.SelectedIndex),
            (tabs, AccessibleRole.PageTabList, AccessibleRole.PageTab, () => tabs.SelectedIndex),
            (pills, AccessibleRole.PageTabList, AccessibleRole.PageTab, () => pills.SelectedIndex),
        })
        {
            var a = Of(control);
            Assert.Equal((role, "One", 2), (a.Role, a.Value, a.GetChildCount()));
            var second = a.GetChild(1)!;
            Assert.Equal((itemRole, "Two"), (second.Role, second.Name));
            Assert.False(second.Bounds.IsEmpty);
            Assert.False(second.State.HasFlag(AccessibleStates.Selected));
            second.DoDefaultAction();
            Assert.Equal(1, selected());
            Assert.True(a.GetChild(1)!.State.HasFlag(AccessibleStates.Selected));
            Assert.Equal("Two", a.Value);
        }
    });
}
