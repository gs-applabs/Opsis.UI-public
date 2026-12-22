using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Text.Json;
using System.Drawing;
internal static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        var root=Path.GetFullPath(args[0]);var output=Directory.CreateDirectory(args[1]).FullName;
        Environment.SetEnvironmentVariable("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS","--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader");
        Application.EnableVisualStyles();
        using var form=new Form{ClientSize=new Size(960,540)};
        using var web=new WebView2{Dock=DockStyle.Fill};
        form.Controls.Add(web);int status=1;
        string test=Path.Combine(root,"qa-parent.html");
        File.WriteAllText(test,"""
<!doctype html><meta charset=utf-8><style>body{margin:0}iframe{position:fixed;inset:0;width:100%;height:100%;border:0}</style><iframe src="index.html"></iframe><script>window.requests=[];const f=document.querySelector('iframe');addEventListener('message',e=>{if(e.source===f.contentWindow&&e.data?.opsis==='subscribe')requests.push(e.data.pointer)});window.send=m=>f.contentWindow.postMessage({opsis:true,...m},'*');window.api=()=>f.contentWindow.OpsisRainGlass;</script>
""");
        form.Shown+=async (_,_)=>{
            try{
                await web.EnsureCoreWebView2Async().WaitAsync(TimeSpan.FromSeconds(45));
                var core=web.CoreWebView2;
                // Hosted Windows may default to reduced motion. Exercise both
                // explicit accessibility states, not bypass the shipping guard.
                await core.CallDevToolsProtocolMethodAsync("Emulation.setEmulatedMedia","{\"features\":[{\"name\":\"prefers-reduced-motion\",\"value\":\"no-preference\"}]}");
                core.SetVirtualHostNameToFolderMapping("glass.test",root,CoreWebView2HostResourceAccessKind.DenyCors);
                var loaded=new TaskCompletionSource<bool>();
                core.NavigationCompleted+=(_,e)=>loaded.TrySetResult(e.IsSuccess);
                core.Navigate("https://glass.test/qa-parent.html");
                if(!await loaded.Task.WaitAsync(TimeSpan.FromSeconds(30)))throw new Exception("Navigation failed");
                async Task Send(string json){await core.ExecuteScriptAsync("send("+json+")");await Task.Delay(150);}
                async Task<string> Capture(string name,double time){
                    var t=JsonSerializer.Serialize(time);
                    var doc=await core.ExecuteScriptAsync("(()=>{for(let i=0;i<120;i++)api().renderAt("+t+");return api().status()})()");
                    await Task.Delay(150);
                    using(var file=File.Create(Path.Combine(output,name+".png")))await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                    return doc;
                }
                bool ready=false;
                for(int i=0;i<80&&!ready;i++){await Task.Delay(250);ready=await core.ExecuteScriptAsync("api()?.status().ready===true")=="true";}
                if(!ready)throw new Exception("Actual WebGL2 scene not ready");
                var initial=await core.ExecuteScriptAsync("api().status()");Console.WriteLine("Initial: "+initial);
                if(await core.ExecuteScriptAsync("api().status().active")!="true")throw new Exception("Live scene inactive: "+initial);
                await Send("{\"type\":\"hello\",\"version\":1}");
                await Send("{\"type\":\"pointer\",\"x\":0,\"y\":0,\"overDesktop\":false}");var neutral=await Capture("neutral",5.25);
                await Send("{\"type\":\"pointer\",\"x\":0.25,\"y\":0.35,\"overDesktop\":true}");var left=await Capture("left",5.25);
                await Send("{\"type\":\"pointer\",\"x\":0.75,\"y\":0.65,\"overDesktop\":true}");var right=await Capture("right",5.25);
                await Send("{\"type\":\"pointer\",\"x\":0,\"y\":0,\"overDesktop\":false}");await Capture("center",5.25);
                await Send("{\"type\":\"props\",\"props\":{\"pointerStrength\":0}}");await Capture("disabled",5.25);
                await Capture("time",11.8);await Capture("loop",35.25);
                await core.CallDevToolsProtocolMethodAsync("Emulation.setEmulatedMedia","{\"features\":[{\"name\":\"prefers-reduced-motion\",\"value\":\"reduce\"}]}");
                await Task.Delay(300);
                var reduced=await core.ExecuteScriptAsync("api().status().reducedMotion&&!api().status().active&&!api().status().rendering");
                await core.CallDevToolsProtocolMethodAsync("Emulation.setEmulatedMedia","{\"features\":[{\"name\":\"prefers-reduced-motion\",\"value\":\"no-preference\"}]}");
                await Task.Delay(300);
                var restored=await core.ExecuteScriptAsync("api().status().active&&!api().status().reducedMotion");
                await Send("{\"type\":\"props\",\"props\":{\"staticView\":true}}");
                var stopped=await core.ExecuteScriptAsync("!api().status().active&&!api().status().rendering&&!api().status().subscribed");
                var subscriptions=await core.ExecuteScriptAsync("requests.includes(true)&&requests.at(-1)===false");
                int Diff(string a,string b){
                    using var x=new Bitmap(Path.Combine(output,a+".png"));using var y=new Bitmap(Path.Combine(output,b+".png"));
                    if(x.Size!=y.Size)throw new Exception("Capture size mismatch");
                    int n=0;for(int j=0;j<x.Height;j++)for(int i=0;i<x.Width;i++)if(x.GetPixel(i,j)!=y.GetPixel(i,j))n++;return n;
                }
                var ln=Diff("left","neutral");var lr=Diff("left","right");var cn=Diff("center","neutral");var dn=Diff("disabled","neutral");var tn=Diff("time","neutral");var loop=Diff("loop","neutral");
                bool pass=ln>100&&lr>100&&cn==0&&dn==0&&tn>100&&loop==0&&stopped=="true"&&subscriptions=="true"&&reduced=="true"&&restored=="true";
                File.WriteAllText(Path.Combine(output,"interaction.json"),JsonSerializer.Serialize(new{scope="WebView2 software GPU, synthetic parent v1 messages; not installed host",neutral,left,right,ln,lr,cn,dn,tn,loop,stopped,subscriptions,reduced,restored,initial,pass},new JsonSerializerOptions{WriteIndented=true}));
                if(!pass)throw new Exception("Fixed-time pixel comparison failed");
                status=0;
            }catch(Exception e){Console.Error.WriteLine(e);}finally{form.Close();}
        };
        Application.Run(form);File.Delete(test);return status;
    }
}
