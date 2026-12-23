using Xunit;

namespace Opsis.UI.Tests;

public class SettingsStoreRecoveryTests
{
    public class Sample { public string Name { get; set; } = "default"; }

    private static string Write(string text)
    {
        var path = Path.Combine(Directory.CreateTempSubdirectory().FullName, "settings.json");
        File.WriteAllText(path, text);
        return path;
    }

    [Theory]
    [InlineData("{\"Name\":\"a\",\"Name\":\"b\"}")]
    [InlineData("{\"schemaVersion\":1,\"schemaVersion\":2}")]
    public void DuplicatedPropertyIsTreatedAsDamage(string text)
    {
        var path = Write(text);
        Assert.Equal("default", new SettingsStore<Sample>(path).Load().Name);
        Assert.True(File.Exists(path + ".corrupt"));
    }

    [Fact]
    public void FileHeldByAnotherProgramStaysWhereItIs()
    {
        var path = Write("{\"schemaVersion\":1,\"Name\":\"mine\"}");
        var store = new SettingsStore<Sample>(path);
        using (new FileStream(path, FileMode.Open, FileAccess.ReadWrite, FileShare.Delete))
            Assert.Equal("default", store.Load().Name);
        Assert.False(File.Exists(path + ".corrupt"));
        Assert.Equal("mine", store.Load().Name);
    }

    [Fact]
    public void FailedRewriteAfterMigrationKeepsTheFileAndTheValue()
    {
        var path = Write("{\"Name\":\"old\"}");
        Directory.CreateDirectory(path + ".tmp");   // the rewrite cannot create its temp file
        Assert.Equal("old", new SettingsStore<Sample>(path).Load().Name);
        Assert.False(File.Exists(path + ".corrupt"));
        Assert.True(File.Exists(path));
    }

    [Fact]
    public void NegativeVersionIsReadAsZero()
    {
        var path = Write("{\"schemaVersion\":-2147483648,\"Name\":\"x\"}");
        var steps = 0;
        Assert.Equal("x", new SettingsStore<Sample>(path).AddMigration(0, _ => steps++).Load().Name);
        Assert.Equal(1, steps);
    }
}
