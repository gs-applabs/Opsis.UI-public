using Xunit;
namespace Opsis.UI.Tests;

public sealed class SystemBackdropLeaseTests
{
    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    public void AcquiresAndRestoresExactPriorMaterial(int initial)
    {
        var lease = new SystemBackdropLease();
        int? current = initial;
        var writes = new List<int>();
        bool Write(int value) { writes.Add(value); current = value; return true; }
        lease.Refresh(true, current, Write, () => current);
        Assert.True(lease.OwnsRequest);
        lease.Refresh(true, current, Write, () => current);
        lease.Refresh(false, current, Write, () => current);
        Assert.Equal(new[] { 3, initial }, writes);
        Assert.False(lease.OwnsRequest);
    }

    [Theory]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    [InlineData(-1)]
    [InlineData(5)]
    [InlineData(null)]
    public void DoesNotTakeForeignOrUnknownMaterial(int? current)
    {
        var lease = new SystemBackdropLease();
        lease.Refresh(true, current, _ => throw new Exception("Unexpected write"), () => current);
        Assert.False(lease.OwnsRequest);
    }

    [Fact]
    public void LaterOwnerIsNeverOverwritten()
    {
        var lease = new SystemBackdropLease();
        lease.Refresh(true, 1, _ => true, () => 3);
        lease.Refresh(true, 2, _ => throw new Exception("Unexpected write"), () => 2);
        Assert.True(lease.Yielded);
        lease.Refresh(false, 2, _ => throw new Exception("Unexpected restore"), () => 2);
        Assert.False(lease.OwnsRequest);
        Assert.False(lease.Yielded);
    }

    [Fact]
    public void FailedRestorationCanRetryButMissingReadbackCannotWrite()
    {
        var lease = new SystemBackdropLease();
        lease.Refresh(true, 0, _ => true, () => null);
        Assert.True(lease.OwnsRequest);
        lease.Refresh(false, 3, _ => false, () => 3);
        lease.Refresh(false, null, _ => throw new Exception("Unexpected write"), () => null);
        Assert.True(lease.OwnsRequest);
        lease.Refresh(false, 3, v => v == 0, () => 0);
        Assert.False(lease.OwnsRequest);
    }

    [Fact]
    public void ResetDuringNativeWriteCannotClaimNewGeneration()
    {
        var lease = new SystemBackdropLease();
        lease.Refresh(true, 0, _ => { lease.Reset(); return true; },
            () => throw new Exception("Read after generation ended"));
        Assert.False(lease.OwnsRequest);
    }

    [Fact]
    public void NestedRefreshCannotStartSecondWriter()
    {
        var lease = new SystemBackdropLease();
        int writes = 0;
        lease.Refresh(true, 1, _ =>
        {
            writes++;
            lease.Refresh(true, 1, _ => throw new Exception("Nested write"), () => 3);
            return true;
        }, () => 3);
        Assert.Equal(1, writes);
        Assert.True(lease.OwnsRequest);
    }

    [Fact]
    public void MismatchedReadbackYieldsAndDoesNotRestore()
    {
        var lease = new SystemBackdropLease();
        lease.Refresh(true, 1, _ => true, () => 2);
        Assert.True(lease.Yielded);
        lease.Refresh(false, 2, _ => throw new Exception("Unexpected restore"), () => 2);
        Assert.False(lease.OwnsRequest);
    }
}
