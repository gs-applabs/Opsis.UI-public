using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Text.Json;
internal static class Program
{
    [STAThread] static int Main(string[] args)
    {
        if(args.Length!=3 || File.Exists(args[2])) return 2;
        Application.EnableVisualStyles();
        using var form=new Form{ClientSize=new Size(640,360)};
        using var web=new WebView2{Dock=DockStyle.Fill};form.Controls.Add(web);
        var status=1;var profile=Path.Combine(Path.GetTempPath(),"opsis-r30-"+Guid.NewGuid().ToString("N"));
        form.Shown+=async (_,_)=>{
            try{
                var env=await CoreWebView2Environment.CreateAsync(userDataFolder:profile);
                await web.EnsureCoreWebView2Async(env).WaitAsync(TimeSpan.FromSeconds(45));
                var core=web.CoreWebView2;var loaded=new TaskCompletionSource<bool>();
                core.NavigationCompleted+=(_,e)=>loaded.TrySetResult(e.IsSuccess);
                core.Navigate(new Uri(Path.GetFullPath(args[0])).AbsoluteUri);
                if(!await loaded.Task.WaitAsync(TimeSpan.FromSeconds(30))) throw new Exception("Navigation failed");
                await core.CallDevToolsProtocolMethodAsync("Emulation.setEmulatedMedia","{\"features\":[{\"name\":\"prefers-reduced-motion\",\"value\":\"no-preference\"}]}");
                Console.WriteLine(await core.ExecuteScriptAsync("JSON.stringify({reduced:matchMedia('(prefers-reduced-motion: reduce)').matches})"));
                var uri=JsonSerializer.Serialize(new Uri(Path.GetFullPath(args[1])).AbsoluteUri);
                await core.ExecuteScriptAsync("bridge=()=>({GetCurrentVideoUri:async()=>"+uri+",AdvanceVideo:async()=>"+uri+"});cfg.mode='Video';cfg.perf={reducedMotion:false};void playCurrentVideo();");
                async Task<JsonElement> state(){
                    using var d=JsonDocument.Parse(await core.ExecuteScriptAsync("(()=>{const v=activeVideo();return {t:v.currentTime,paused:v.paused,w:v.videoWidth,h:v.videoHeight,error:v.error?.code??0,reduced:reduceWallpaperMotion(),hostPaused:isPaused,muted:v.muted,ready:v.readyState}})()"));
                    return d.RootElement.Clone();
                }
                async Task<JsonElement> until(Func<JsonElement,bool> predicate){
                    for(int i=0;i<100;i++){var s=await state();if(s.GetProperty("error").GetInt32()!=0)throw new Exception("Media error "+s);if(predicate(s))return s;await Task.Delay(100);}
                    throw new Exception("Playback timeout "+await state());
                }
                var playing=await until(s=>s.GetProperty("w").GetInt32()==192&&s.GetProperty("h").GetInt32()==108&&!s.GetProperty("paused").GetBoolean()&&s.GetProperty("t").GetDouble()>.4);
                await core.ExecuteScriptAsync("window.motionDeskSetPaused(true)");
                var paused=await until(s=>s.GetProperty("paused").GetBoolean());
                await Task.Delay(500);var still=await state();
                if(Math.Abs(still.GetProperty("t").GetDouble()-paused.GetProperty("t").GetDouble())>.05)throw new Exception("Pause clock advanced");
                await core.ExecuteScriptAsync("window.motionDeskSetPaused(false)");
                var resumed=await until(s=>!s.GetProperty("paused").GetBoolean()&&s.GetProperty("t").GetDouble()>still.GetProperty("t").GetDouble()+.25);
                await core.ExecuteScriptAsync("window.motionDeskSetPaused(true)");var before=await state();
                await core.ExecuteScriptAsync("void playCurrentVideo()");await Task.Delay(200);var after=await state();
                if(!after.GetProperty("paused").GetBoolean()||Math.Abs(after.GetProperty("t").GetDouble()-before.GetProperty("t").GetDouble())>.05)throw new Exception("Same URI refresh reset or resumed");
                var result=new {hostPagePlayback=true,clockPauseResume=true,sameUriRefreshPreserved=true,bridgeIsTestDouble=true,desktopWorkerWCertified=false,hardwareCertified=false,webViewVersion=core.Environment.BrowserVersionString,playing,paused,still,resumed,after};
                using var output=new FileStream(args[2],FileMode.CreateNew);
                JsonSerializer.Serialize(output,result,new JsonSerializerOptions{WriteIndented=true});
                Console.WriteLine(JsonSerializer.Serialize(result));status=0;
            }catch(Exception e){Console.Error.WriteLine(e);}finally{form.Close();}
        };
        Application.Run(form);web.Dispose();
        try{Directory.Delete(profile,true);}catch(IOException){}catch(UnauthorizedAccessException){}
        return status;
    }
}