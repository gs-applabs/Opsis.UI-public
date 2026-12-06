using MotionDesk.Services;
using System.Text.Json;
var result=WallpaperGalleryCatalog.Inspect(args[0]);
var items=result.Entries.Where(x=>x.Id==args[1]).ToArray();
if(args[2]=="absent" && items.Length!=0) throw new Exception("Staged scene leaked into gallery");
if(args[2]=="present" && (items.Length!=1 || !File.Exists(items[0].PosterPath) || !File.Exists(items[0].IndexPath)))throw new Exception("Gallery discovery failed");
if(result.ScanLimited)throw new Exception("Unexpected scan limit");
Console.WriteLine(JsonSerializer.Serialize(new{mode=args[2],found=items.Length,actualHostCatalog=true,settingsStub=true,fullInstallerCertified=false}));
