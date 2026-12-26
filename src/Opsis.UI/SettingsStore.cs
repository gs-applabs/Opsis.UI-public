using System.Text.Json;
using System.Text.Json.Nodes;

namespace Opsis.UI;

/// <summary>
/// The shared settings file of the Opsis family: JSON with a <c>schemaVersion</c> number, step-by-step migrations and an atomic write
/// (temp file + replace, one <c>.bak</c> of the last good file). A damaged file never throws: it is moved to <c>.corrupt</c> and defaults are used.
/// A file that only cannot be opened right now is not damaged: it stays where it is.
/// Toolkit independent. An existing flat settings file without <c>schemaVersion</c> is read as version 0 and migrated.
/// </summary>
public sealed class SettingsStore<T> where T : class, new()
{
    private static readonly JsonSerializerOptions Options = new() { WriteIndented = true, PropertyNameCaseInsensitive = true };
    private readonly object gate = new();
    private readonly SortedDictionary<int, Action<JsonObject>> migrations = new();

    public string Path { get; }

    /// <summary>The version this build writes.</summary>
    public int CurrentVersion { get; }

    /// <param name="currentVersion">Version this build writes (&gt;= 1).</param>
    public SettingsStore(string path, int currentVersion = 1)
    {
        Path = path ?? throw new ArgumentNullException(nameof(path));
        CurrentVersion = Math.Max(1, currentVersion);
    }

    /// <summary>Registers the step that turns version <paramref name="fromVersion"/> into <paramref name="fromVersion"/> + 1 (it edits the JSON object in place).</summary>
    public SettingsStore<T> AddMigration(int fromVersion, Action<JsonObject> step)
    {
        migrations[fromVersion] = step ?? throw new ArgumentNullException(nameof(step));
        return this;
    }

    /// <summary>Loads and migrates. Missing, unreadable or damaged file -> a new default object. A file written by a NEWER version is read as it is (unknown fields are kept out, nothing is downgraded until <see cref="Save"/>).</summary>
    public T Load()
    {
        lock (gate)
        {
            if (!File.Exists(Path) || ReadText() is not { } text) return new T();
            try
            {
                var node = JsonNode.Parse(text) as JsonObject ?? throw new JsonException("not an object");
                var version = Math.Max(0, node["schemaVersion"]?.GetValue<int>() ?? 0);
                var migrated = false;
                while (version < CurrentVersion)
                {
                    if (migrations.TryGetValue(version, out var step)) step(node);
                    version++;
                    migrated = true;
                }
                node["schemaVersion"] = Math.Max(version, node["schemaVersion"]?.GetValue<int>() ?? 0);
                var value = node.Deserialize<T>(Options) ?? new T();
                if (migrated) TryWrite(node); // keep the file in the new shape
                return value;
            }
            // ArgumentException: JsonObject reports a duplicated property name with it.
            catch (Exception ex) when (ex is JsonException or InvalidOperationException or FormatException or ArgumentException)
            {
                Quarantine();
                return new T();
            }
        }
    }

    /// <summary>Atomic write with <c>schemaVersion</c>. Returns false (never throws) when the disk refuses.</summary>
    public bool Save(T value)
    {
        lock (gate)
        {
            try
            {
                var node = JsonSerializer.SerializeToNode(value, Options) as JsonObject ?? new JsonObject();
                node.Remove("schemaVersion");
                var withVersion = new JsonObject { ["schemaVersion"] = CurrentVersion };
                foreach (var kv in node.ToList()) { node.Remove(kv.Key); withVersion[kv.Key] = kv.Value; }
                WriteNode(withVersion);
                return true;
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException) { return false; }
        }
    }

    /// <summary>Calls <paramref name="onChanged"/> (once per burst of writes, on the UI thread when there is one) when ANOTHER app changes this file.</summary>
    public IDisposable Watch(Action onChanged) => SettingsWatcher.Watch(Path, onChanged);

    /// <summary>The file's text, or null when it stays unreadable (held by another program, no permission).</summary>
    private string? ReadText()
    {
        for (var attempt = 1; ; attempt++)
        {
            try { return File.ReadAllText(Path); }
            catch (IOException) when (attempt < 5) { Thread.Sleep(40); }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { return null; }
        }
    }

    private void TryWrite(JsonObject node)
    {
        try { WriteNode(node); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { /* the loaded value is still good; the next Save writes it */ }
    }

    private void WriteNode(JsonObject node)
    {
        var dir = System.IO.Path.GetDirectoryName(System.IO.Path.GetFullPath(Path));
        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
        // Each writer owns its staging file. Separate store instances (or
        // processes) must not truncate or move another writer's temporary data.
        var tmp = Path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        bool created = false;
        try
        {
            using (var stream = new FileStream(tmp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                created = true;
                using var writer = new StreamWriter(stream);
                writer.Write(node.ToJsonString(Options));
            }
            if (File.Exists(Path)) File.Replace(tmp, Path, Path + ".bak");
            else File.Move(tmp, Path);
        }
        finally
        {
            if (created)
            {
                try { File.Delete(tmp); }
                catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }
            }
        }
    }

    private void Quarantine()
    {
        try { File.Move(Path, Path + ".corrupt", true); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { /* nothing more to do: defaults are used */ }
    }
}
