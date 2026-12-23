namespace Opsis.UI;

/// <summary>What the custom-painted controls tell a screen reader: their role, their value and their items.</summary>
internal static class Accessibility
{
    /// <summary>A role plus a value read live from the control; <paramref name="write"/> null means read-only.</summary>
    internal class ValueObject(Control owner, AccessibleRole role, Func<string?> read, Action<string>? write = null)
        : Control.ControlAccessibleObject(owner)
    {
        public override AccessibleRole Role => Owner!.AccessibleRole == AccessibleRole.Default ? role : Owner.AccessibleRole;
        public override string? Value
        {
            get => read();
            set { if (value is not null && Owner!.Enabled) write?.Invoke(value); }
        }
    }

    /// <summary>A single-selection strip or list: one child object per item, the selected item as the value.</summary>
    internal sealed class ItemsObject(Control owner, AccessibleRole role, AccessibleRole itemRole, Func<IReadOnlyList<string>> items,
        Func<int> selected, Action<int> select, Func<int, Rectangle> bounds)
        : ValueObject(owner, role, () => selected() is var i && i >= 0 && i < items().Count ? items()[i] : "")
    {
        public override int GetChildCount() => items().Count;
        public override AccessibleObject? GetChild(int index) => index >= 0 && index < items().Count ? new Item(this, index) : null;
        public override AccessibleObject? GetSelected() => GetChild(selected());
        public override AccessibleObject? GetFocused() => Owner!.Focused ? GetSelected() : null;

        public override AccessibleObject? HitTest(int x, int y)
        {
            var point = Owner!.PointToClient(new Point(x, y));
            for (var i = 0; i < items().Count; i++)
                if (bounds(i).Contains(point)) return new Item(this, i);
            return base.HitTest(x, y);
        }

        private sealed class Item(ItemsObject list, int index) : AccessibleObject
        {
            private Control Owner => list.Owner!;
            public override string? Name => index < list.Items.Count ? list.Items[index] : null;
            public override AccessibleRole Role => list.ItemRole;
            public override AccessibleObject Parent => list;
            public override Rectangle Bounds => Owner.IsHandleCreated ? Owner.RectangleToScreen(list.ItemBounds(index)) : Rectangle.Empty;
            public override AccessibleStates State
            {
                get
                {
                    var state = AccessibleStates.Selectable | AccessibleStates.Focusable;
                    if (list.Selected == index) state |= AccessibleStates.Selected | (Owner.Focused ? AccessibleStates.Focused : AccessibleStates.None);
                    if (!Owner.Enabled) state |= AccessibleStates.Unavailable;
                    return state;
                }
            }
            public override string DefaultAction => "Select";
            public override void DoDefaultAction() { if (Owner.Enabled) list.Select(index); }
            public override void Select(AccessibleSelection flags)
            {
                if ((flags & (AccessibleSelection.TakeSelection | AccessibleSelection.AddSelection)) != 0) DoDefaultAction();
                if ((flags & AccessibleSelection.TakeFocus) != 0 && Owner.Enabled) Owner.Focus();
            }
        }

        private IReadOnlyList<string> Items => items();
        private int Selected => selected();
        private AccessibleRole ItemRole => itemRole;
        private Rectangle ItemBounds(int i) => bounds(i);
        private void Select(int i) => select(i);
    }
}
