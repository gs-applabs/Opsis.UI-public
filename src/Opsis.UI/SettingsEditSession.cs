namespace Opsis.UI;

/// <summary>
/// A bounded, UI-framework-neutral draft for advanced settings screens. Changes are not persisted
/// until <see cref="Apply"/> succeeds. The host supplies deep copying and semantic equality,
/// and remains responsible for disk I/O and reverting external previews.
/// </summary>
/// <remarks>
/// The clone delegate must return an independent snapshot, including nested mutable collections.
/// Neither <see cref="Working"/> nor <see cref="Baseline"/> exposes internal state.
/// </remarks>
public sealed class SettingsEditSession<T> where T : notnull
{
    private readonly Func<T, T> clone;
    private readonly Func<T, T, bool> same;
    private readonly List<T> undo = new();
    private readonly List<T> redo = new();
    private T baseline;
    private T current;

    public SettingsEditSession(T initial, Func<T, T> deepCopy, Func<T, T, bool> semanticallyEqual, int historyLimit = 20)
    {
        ArgumentNullException.ThrowIfNull(initial);
        clone = deepCopy ?? throw new ArgumentNullException(nameof(deepCopy));
        same = semanticallyEqual ?? throw new ArgumentNullException(nameof(semanticallyEqual));
        HistoryLimit = Math.Clamp(historyLimit, 1, 100);
        baseline = Clone(initial);
        current = Clone(initial);
    }

    public event EventHandler? Changed;
    public int HistoryLimit { get; }
    public T Baseline => Clone(baseline);
    public T Working => Clone(current);
    public bool HasChanges => !same(baseline, current);
    public bool CanUndo => undo.Count > 0;
    public bool CanRedo => redo.Count > 0;
    public int UndoCount => undo.Count;
    public int RedoCount => redo.Count;

    private T Clone(T value) => clone(value) ?? throw new InvalidOperationException("The copy function returned null.");

    /// <summary>Edits a detached snapshot. Returns false for a semantically unchanged result.</summary>
    public bool Update(Action<T> edit)
    {
        ArgumentNullException.ThrowIfNull(edit);
        var next = Clone(current);
        edit(next);
        return Replace(next);
    }

    /// <summary>Restores a preset or replaces the working draft, preserving undo history.</summary>
    public bool Replace(T proposed)
    {
        ArgumentNullException.ThrowIfNull(proposed);
        var next = Clone(proposed);
        if (same(current, next)) return false;
        Push(undo, current);
        current = next;
        redo.Clear();
        Changed?.Invoke(this, EventArgs.Empty);
        return true;
    }

    public bool Undo()
    {
        if (undo.Count == 0) return false;
        Push(redo, current);
        current = Pop(undo);
        Changed?.Invoke(this, EventArgs.Empty);
        return true;
    }

    public bool Redo()
    {
        if (redo.Count == 0) return false;
        Push(undo, current);
        current = Pop(redo);
        Changed?.Invoke(this, EventArgs.Empty);
        return true;
    }

    /// <summary>Calls the persistence delegate with a copy. On failure state/history stay untouched.</summary>
    public void Apply(Action<T> persist)
    {
        ArgumentNullException.ThrowIfNull(persist);
        var saved = Clone(current);
        persist(Clone(saved)); // may throw: commit only after persistence returns
        baseline = Clone(saved);
        current = Clone(saved);
        undo.Clear();
        redo.Clear();
        Changed?.Invoke(this, EventArgs.Empty);
    }

    /// <summary>Discards unsaved edits. The host should also restore any external preview.</summary>
    public void Cancel()
    {
        current = Clone(baseline);
        undo.Clear();
        redo.Clear();
        Changed?.Invoke(this, EventArgs.Empty);
    }

    private void Push(List<T> history, T value)
    {
        if (history.Count == HistoryLimit) history.RemoveAt(0);
        history.Add(Clone(value));
    }

    private static T Pop(List<T> history)
    {
        var at = history.Count - 1;
        var value = history[at];
        history.RemoveAt(at);
        return value;
    }
}
