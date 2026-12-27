using System;

namespace Opsis.UI;

// Shared own-window DWM backdrop lease, reconciled from Spectrum EPIFANEIA. No HWND or WinForms dependencies: the
// caller resets the lease on destruction, even if a numeric handle is reused.
public sealed class SystemBackdropLease
{
    public const int Acrylic = 3;
    private int? _before;
    private int _material;
    public int? OwnedMaterial => OwnsRequest ? _material : null;
    private bool _yielded;
    public bool OwnsRequest => _before.HasValue && !_yielded;
    public bool Yielded => _yielded;

    public void Reset()
    {
        unchecked { _generation++; }
        _before = null;
        _material = 0;
        _yielded = false;
    }

    public void Refresh(bool enabled, int? current, Func<int,bool> write, Func<int?> read)
        => Refresh(enabled ? Acrylic : null, current, write, read);

    /// <summary>One own-window lease for Mica or Acrylic; null releases it.
    /// A material switch retains the original restore value.</summary>
    public void Refresh(int? requested, int? current, Func<int,bool> write, Func<int?> read)
    {
        if (requested is not (null or 2 or 3)) throw new ArgumentOutOfRangeException(nameof(requested));
        ArgumentNullException.ThrowIfNull(write);
        ArgumentNullException.ThrowIfNull(read);
        if (_refreshing) return;
        _refreshing = true;
        int generation = _generation;
        try { RefreshCore(requested, current, write, read, generation); }
        finally { _refreshing = false; }
    }

    private bool _refreshing;
    private int _generation;
    private void RefreshCore(int? requested, int? current, Func<int,bool> write, Func<int?> read, int generation)
    {
        if (requested is null && _yielded) { Reset(); return; }
        // No readback means no new write or blind restoration.
        if (current is not int observed || observed is < 0 or > 4) return;
        if (requested is int material)
        {
            if (_yielded) return;
            if (_before.HasValue)
            {
                if (observed != _material) { _yielded = true; return; }
                if (material == _material || !write(material) || generation != _generation) return;
                _material = material;
                if (read() is int switched && switched != material && generation == _generation) _yielded = true;
                return;
            }
            // Respect explicit Mica, Acrylic and tabbed materials.
            if (observed is not (0 or 1) || !write(material) || generation != _generation) return;
            _before = observed;
            _material = material;
            if (read() is int actual && actual != material && generation == _generation) _yielded = true;
            return;
        }
        if (_before is not int before) return;
        if (observed != _material) { Reset(); return; }
        if (write(before) && generation == _generation && read() == before && generation == _generation) Reset();
        // Keep the lease if readback was lost or restoration failed. A later
        // successful read can retire it or retry without guessing.
    }
}
