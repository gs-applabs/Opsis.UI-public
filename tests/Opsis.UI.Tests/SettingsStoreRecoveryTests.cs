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
        // Reading succeeds but replacing the live file is denied on Windows.
        using (new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Equal("old", new SettingsStore<Sample>(path).Load().Name);
        Assert.False(File.Exists(path + ".corrupt"));
        Assert.Equal("{\"Name\":\"old\"}", File.ReadAllText(path));
        Assert.Empty(Directory.GetFiles(Path.GetDirectoryName(path)!, "*.tmp"));
    }

    [Fact]
    public void NegativeVersionIsReadAsZero()
    {
        var path = Write("{\"schemaVersion\":-2147483648,\"Name\":\"x\"}");
        var steps = 0;
        Assert.Equal("x", new SettingsStore<Sample>(path).AddMigration(0, _ => steps++).Load().Name);
        Assert.Equal(1, steps);
    }

    [Fact]
    public void SaveDoesNotOverwriteAnotherWritersStagingFile()
    {
        var path = Write("{\"schemaVersion\":1,\"Name\":\"old\"}");
        var staging = path + ".tmp";
        try
        {
            File.WriteAllText(staging, "unrelated staged data");
            var store = new SettingsStore<Sample>(path);
            Assert.True(store.Save(new Sample { Name = "new" }));
            Assert.Equal("new", store.Load().Name);
            Assert.Equal("unrelated staged data", File.ReadAllText(staging));
            Assert.Equal(new[] { staging }, Directory.GetFiles(Path.GetDirectoryName(path)!, "*.tmp"));
            Assert.Contains("old", File.ReadAllText(path + ".bak"));
        }
        finally { Directory.Delete(Path.GetDirectoryName(path)!, true); }
    }

    [Fact]
    public void ConcurrentStoresLeaveOneCompleteDocumentAndNoOwnedStagingFiles()
    {
        var path = Write("{\"schemaVersion\":1,\"Name\":\"old\"}");
        try
        {
            var values = Enumerable.Range(0, 12).Select(i => $"{i:D2}:" + new string((char)('A' + i), 4096)).ToArray();
            var results = new bool[values.Length];
            Parallel.For(0, values.Length, i =>
            {
                results[i] = new SettingsStore<Sample>(path).Save(new Sample { Name = values[i] });
            });
            Assert.Contains(true, results);
            Assert.Contains(new SettingsStore<Sample>(path).Load().Name, values);
            Assert.Empty(Directory.GetFiles(Path.GetDirectoryName(path)!, "*.tmp"));
            Assert.False(File.Exists(path + ".corrupt"));
        }
        finally { Directory.Delete(Path.GetDirectoryName(path)!, true); }
    }

    [Fact]
    public void DeterministicDamagedSettingsCorpusKeepsRecoverableInput()
    {
        var directory = Directory.CreateTempSubdirectory().FullName;
        var path = Path.Combine(directory, "settings.json");
        var random = new Random(20261226);
        string[] seeds =
        [
            "{\"schemaVersion\":1,\"Name\":\"Ελληνικά — café\"}",
            "{\"schemaVersion\":2147483647,\"Name\":\"future\",\"extra\":[1,true,null]}",
            "{\"schemaVersion\":-1,\"Name\":\"legacy\"}",
            "{\"schemaVersion\":1,\"Name\":\"a\",\"Name\":\"b\"}",
            "{\"schemaVersion\":1e300,\"Name\":{}}"
        ];
        string[] fragments = ["", "{}", "[]", "\\u0000", "\"", ":", "null", "-999999999999999999999", "😀", "ά"];
        try
        {
            for (int i = 0; i < 320; i++)
            {
                var text = seeds[i % seeds.Length];
                if (i >= seeds.Length)
                {
                    int start = random.Next(text.Length + 1);
                    int length = random.Next(text.Length - start + 1);
                    text = text.Remove(start, length).Insert(start, fragments[random.Next(fragments.Length)]);
                }
                File.Delete(path + ".corrupt");
                File.Delete(path + ".bak");
                File.WriteAllText(path, text);
                byte[] original = File.ReadAllBytes(path);
                Assert.NotNull(new SettingsStore<Sample>(path).Load());
                if (File.Exists(path + ".corrupt"))
                {
                    Assert.Equal(original, File.ReadAllBytes(path + ".corrupt"));
                    Assert.False(File.Exists(path));
                }
                else
                {
                    Assert.True(File.Exists(path));
                    if (!File.ReadAllBytes(path).SequenceEqual(original))
                        Assert.Equal(original, File.ReadAllBytes(path + ".bak"));
                }
                Assert.Empty(Directory.GetFiles(directory, "*.tmp"));
            }
        }
        finally { Directory.Delete(directory, true); }
    }
}
