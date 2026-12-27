using System;

namespace Opsis.UI;

// Shared own-window DWM backdrop lease, reconciled from Spectrum EPIFANEIA. No HWND or WinForms dependencies: the
// caller resets the lease on destruction, even if a numeric handle is reused.
public sealed class SystemBackdropLease
{
    public const int Acrylic = 3;
    private int? _before;
    private bool _yielded;
    public bool OwnsRequest => _before.HasValue && !_yielded;
    public bool Yielded => _yielded;

    public void Reset()
    {
        unchecked { _generation++; }
        _before = null;
        _yielded = false;
    }

    public void Refresh(bool enabled, int? current, Func<int,bool> write, Func<int?> read)
    {
        ArgumentNullException.ThrowIfNull(write);
        ArgumentNullException.ThrowIfNull(read);
        if (_refreshing) return;
        _refreshing = true;
        int generation = _generation;
        try { RefreshCore(enabled, current, write, read, generation); }
        finally { _refreshing = false; }
    }

    private bool _refreshing;
    private int _generation;
    private void RefreshCore(bool enabled, int? current, Func<int,bool> write, Func<int?> read, int generation)
    {
        if (!enabled && _yielded) { Reset(); return; }
        // No readback means no new write or blind restoration.
        if (current is not int observed || observed is < 0 or > 4) return;
        if (enabled)
        {
            if (_yielded) return;
            if (_before.HasValue)
            {
                if (observed != Acrylic) _yielded = true;
                return;
            }
            // Respect explicit Mica, Acrylic and tabbed materials.
            if (observed is not (0 or 1) || !write(Acrylic) || generation != _generation) return;
            _before = observed;
            if (read() is int actual && actual != Acrylic && generation == _generation) _yielded = true;
            return;
        }
        if (_before is not int before) return;
        if (observed != Acrylic) { Reset(); return; }
        if (write(before) && generation == _generation && read() == before && generation == _generation) Reset();
        // Keep the lease if readback was lost or restoration failed. A later
        // successful read can retire it or retry without guessing.
    }
}
