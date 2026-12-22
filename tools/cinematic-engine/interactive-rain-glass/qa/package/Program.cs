using MotionDesk.Services;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;

internal static class Program
{
    static string Hash(Stream stream)=>Convert.ToHexString(SHA256.HashData(stream)).ToLowerInvariant();
    static string HashFile(string p){using var s=File.OpenRead(p);return Hash(s);}
    static Dictionary<string,string> ZipInventory(string file){
        using var z=ZipFile.OpenRead(file);
        return z.Entries.Where(x=>!x.FullName.EndsWith('/')).ToDictionary(x=>x.FullName,x=>{using var s=x.Open();return Hash(s);},StringComparer.Ordinal);
    }
    static Dictionary<string,string> DirectoryInventory(string root)=>Directory.EnumerateFiles(root,"*",SearchOption.AllDirectories)
        .ToDictionary(x=>Path.GetRelativePath(root,x).Replace('\\','/'),HashFile,StringComparer.Ordinal);
    static void Same(Dictionary<string,string> expected,Dictionary<string,string> actual){
        if(expected.Count!=actual.Count||expected.Any(x=>!actual.TryGetValue(x.Key,out var h)||h!=x.Value))throw new Exception("package bytes/inventory changed");
    }
    static void MustReject(Action f){
        try{f();}catch(InvalidDataException){return;}catch(IOException){return;}
        throw new Exception("unsafe archive operation did not fail");
    }
    static void AttackZip(string path,params string[] files){
        using var z=ZipFile.Open(path,ZipArchiveMode.Create);
        foreach(var name in files){using var w=new StreamWriter(z.CreateEntry(name).Open());w.Write("fixture");}
    }
    static int Main(string[] args){
        if(args.Length!=2)throw new ArgumentException("expected exact review ZIP and new evidence directory");
        var source=Path.GetFullPath(args[0]);var output=Path.GetFullPath(args[1]);
        if(Directory.Exists(output)||File.Exists(output))throw new IOException("new output required");
        Directory.CreateDirectory(output);
        var sandbox=Path.Combine(output,"disposable-host-packages");Directory.CreateDirectory(sandbox);
        var checks=new List<string>();var original=HashFile(source);var expected=ZipInventory(source);
        var install=Path.Combine(sandbox,"packages");var second=Path.Combine(sandbox,"reimport");
        var preview=WallpaperPackages.Inspect(source);
        if(Directory.Exists(install)||preview.EntryPoint!="index.html"||preview.Files.Count!=expected.Count||preview.ScriptCount<3||!preview.Files.ToHashSet(StringComparer.Ordinal).SetEquals(expected.Keys))throw new Exception("inspect mismatch");
        checks.Add("read-only actual host preview");
        var index=WallpaperPackages.Import(source,install);
        var firstRoot=Path.GetDirectoryName(index)!;Same(expected,DirectoryInventory(firstRoot));checks.Add("actual host import exact payload");
        var next=WallpaperPackages.Import(source,install);
        var secondRoot=Path.GetDirectoryName(next)!;
        if(firstRoot==secondRoot)throw new Exception("import overwrote previous package");
        Same(expected,DirectoryInventory(firstRoot));Same(expected,DirectoryInventory(secondRoot));checks.Add("collision-safe reimport");
        var export=Path.Combine(sandbox,"export.zip");WallpaperPackages.Export(index,export);
        Same(expected,ZipInventory(export));checks.Add("actual host export exact payload");
        var round=WallpaperPackages.Import(export,second);Same(expected,DirectoryInventory(Path.GetDirectoryName(round)!));checks.Add("export/import roundtrip");
        var originalExport=HashFile(export);
        // An invalid source must not overwrite an existing export.
        MustReject(()=>WallpaperPackages.Export(Path.Combine(firstRoot,"absent","index.html"),export));
        if(HashFile(export)!=originalExport)throw new Exception("prior export modified");
        checks.Add("failed export preserves previous bytes");
        foreach(var (name,entries) in new (string,string[])[]{
            ("traversal",new[]{"index.html","../escaped.txt"}),
            ("case-collision",new[]{"index.html","INDEX.HTML"}),
            ("file-directory",new[]{"index.html","a","a/b.js"}),
            ("ambiguous",new[]{"one/index.html","two/index.html"}),
            ("unsafe-segment",new[]{"index.html","a./x.js"})}){
            var invalid=Path.Combine(sandbox,name+".zip");AttackZip(invalid,entries);
            MustReject(()=>WallpaperPackages.Inspect(invalid));
            MustReject(()=>WallpaperPackages.Import(invalid,install));
            if(Directory.GetDirectories(install).Length!=2||Directory.GetFileSystemEntries(install).Any(x=>Path.GetFileName(x).StartsWith(".opsis-import-")))throw new Exception("partial invalid import");
            checks.Add("reject "+name);
        }
        // Repeat exact-byte checks after all negative cases.
        Same(expected,DirectoryInventory(firstRoot));Same(expected,DirectoryInventory(secondRoot));
        if(HashFile(source)!=original||HashFile(export)!=originalExport||File.Exists(Path.Combine(sandbox,"escaped.txt")))throw new Exception("external input changed");
        checks.Add("all inputs unchanged");
        var report=new {scope="actual OPSIS WallpaperPackages owner; disposable filesystem; no app installer, no execution of wallpaper",hostSource="62c07a03e22d534422be92674ee3e7bd2ab58f05",sourceSHA256=original,exportSHA256=originalExport,checks,filesVerified=expected.Count,inventory=expected,preview.ScriptCount,preview.UncompressedBytes,approved=false,installerEligible=false,physicalGPUCertified=false,pass=true};
        File.WriteAllText(Path.Combine(output,"package-roundtrip.json"),JsonSerializer.Serialize(report,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine(JsonSerializer.Serialize(report));
        return 0;
    }
}
