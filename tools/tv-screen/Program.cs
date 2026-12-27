using System.Diagnostics;
using System.ServiceProcess;
namespace TvScreen;

// One button for the TV as an extra PC screen. TV screen off: start Sunshine, open Moonlight's Desktop on the Streamer.
// TV screen on: close Moonlight, stop Sunshine. While the TV is on this stays in the background, and it stops Sunshine
// by itself a minute after the TV disconnects (Back on the remote, TV off).
static class Program
{
    const string Service="SunshineService", Moonlight="com.limelight", SunshineLog=@"C:\Program Files\Sunshine\config\sunshine.log";
    static readonly string Log=Path.Combine(AppContext.BaseDirectory,"tv-screen.log"), Remembered=Path.Combine(AppContext.BaseDirectory,"streamer.txt"), Layout=Path.Combine(AppContext.BaseDirectory,"layout.txt");
    static Status ui=null!;

    [STAThread] static void Main(string[] args) {
        ApplicationConfiguration.Initialize();
        using var busy=new Mutex(false,"TvScreen.Busy");
        bool mine; try { mine=busy.WaitOne(0); } catch(AbandonedMutexException) { mine=true; }
        if(!mine)return; // a start or stop is already running and shows its own window
        ui=new Status(); bool watch=false, held=true;
        void Release() { if(held) { held=false; busy.ReleaseMutex(); } }
        ui.Shown+=async (_,_)=>{
            try {
                bool on=args.Contains("--stop")||!args.Contains("--start")&&TvOn();
                if(on)await Stop(); else { watch=true; await Start(); } // also watched after a failed start, so Sunshine is never left running
                await Task.Delay(1500); ui.Close();
            } catch(Exception ex) { Write("Failed: "+ex.Message); Release(); ui.Fail(ex is Plain?ex.Message:"Something went wrong: "+ex.Message); }
        };
        Application.Run(ui);
        Release();
        if(watch)Watch();
    }

    sealed class Plain(string message):Exception(message);
    static void Write(string s) { try { if(File.Exists(Log)&&new FileInfo(Log).Length>200_000)File.Delete(Log); File.AppendAllText(Log,$"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {s}\r\n"); } catch(IOException) {} }
    static void Say(string s) { Write(s); ui.Say(s); }

    static async Task Start() {
        Say("Finding the TV…");
        string tv=await FindStreamer();
        if(!TvOn()) { ClearTv(); File.WriteAllText(Layout,Screens.Save()); }
        Say("Starting Sunshine…");
        await Service_(true);
        await Adb(tv,"shell input keyevent KEYCODE_WAKEUP");
        if(!await Until(60,SunshineAnswers))throw new Plain("Sunshine started but isn't answering. Click the button again in a minute.");
        Say("Opening the TV screen…");
        // Moonlight's own shortcut entry: it goes straight into the Desktop stream.
        string o=await Adb(tv,$"shell am start -n {Moonlight}/.ShortcutTrampoline --es UUID {await PcId()} --es AppName Desktop");
        if(o.Contains("Error"))throw new Plain("The TV wouldn't open Moonlight.");
        if(!await Until(75,()=>Task.FromResult(TvOn())))throw new Plain("The TV didn't connect. Look at the TV for a message from Moonlight, then click the button again.");
        Say("The TV screen is on");
    }

    static async Task Stop() {
        Say("Turning the TV screen off…");
        try { await Adb(await FindStreamer(),$"shell am force-stop {Moonlight}"); }
        catch(Plain ex) { Write("Stopping without the TV: "+ex.Message); }
        // Sunshine puts the screens back a few seconds after the TV leaves, so it is stopped after that.
        await Until(12,()=>Task.FromResult(!TvOn()));
        await Service_(false);
        await Task.Delay(1500);
        ClearTv();
        if(File.Exists(Layout)) { var fix=Screens.Restore(File.ReadAllText(Layout)); if(fix!="")Write("Screens put back: "+fix); }
        Say("The TV screen is off");
    }

    static void Watch() {
        DateTime? gone=null;
        while(true) {
            Thread.Sleep(3000);
            using var s=new ServiceController(Service); if(s.Status is ServiceControllerStatus.Stopped or ServiceControllerStatus.StopPending)return;
            if(TvOn()) { gone=null; continue; }
            gone??=DateTime.UtcNow;
            if(DateTime.UtcNow-gone<TimeSpan.FromSeconds(60))continue;
            using var busy=new Mutex(false,"TvScreen.Busy"); bool mine; try { mine=busy.WaitOne(0); } catch(AbandonedMutexException) { mine=true; }
            if(!mine)return; // the button was just clicked: that run decides
            try { Write("The TV left a minute ago, stopping Sunshine"); Service_(false).GetAwaiter().GetResult(); ClearTv(); } catch(Exception ex) { Write("Stop after disconnect: "+ex.Message); } finally { busy.ReleaseMutex(); }
            return;
        }
    }

    static void ClearTv() { var s=Screens.TvOff(); if(s!="") { Write(s); Thread.Sleep(1500); } }
    // Sunshine's log starts fresh with the service and names every connect and disconnect. The screens can't tell: Windows may show the virtual one without the TV.
    static bool TvOn() {
        using(var s=new ServiceController(Service))if(s.Status!=ServiceControllerStatus.Running)return false;
        try { using var f=new StreamReader(new FileStream(SunshineLog,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)); var t=f.ReadToEnd(); return t.LastIndexOf("CLIENT CONNECTED",StringComparison.Ordinal)>t.LastIndexOf("CLIENT DISCONNECTED",StringComparison.Ordinal); } catch(IOException) { return false; }
    }

    static async Task Service_(bool run) {
        await Task.Run(()=>{
            using var s=new ServiceController(Service);
            var want=run?ServiceControllerStatus.Running:ServiceControllerStatus.Stopped;
            try {
                if(s.Status==want)return;
                if(run) { if(s.Status==ServiceControllerStatus.StopPending)s.WaitForStatus(ServiceControllerStatus.Stopped,TimeSpan.FromSeconds(40)); s.Start(); }
                else if(s.Status!=ServiceControllerStatus.StopPending)s.Stop();
                s.WaitForStatus(want,TimeSpan.FromSeconds(45));
            } catch(Exception ex) when(ex is InvalidOperationException or System.ServiceProcess.TimeoutException) {
                Write("Service: "+(ex.InnerException?.Message??ex.Message)); throw new Plain($"Windows didn't {(run?"start":"stop")} Sunshine: {ex.InnerException?.Message??ex.Message}");
            }
        });
    }

    static readonly HttpClient http=new(){Timeout=TimeSpan.FromSeconds(2)};
    static async Task<bool> SunshineAnswers() { try { return (await http.GetStringAsync("http://127.0.0.1:47989/serverinfo")).Contains("hostname"); } catch(Exception ex) when(ex is HttpRequestException or TaskCanceledException) { return false; } }
    static async Task<string> PcId() { var m=System.Text.RegularExpressions.Regex.Match(await http.GetStringAsync("http://127.0.0.1:47989/serverinfo"),"<uniqueid>([0-9A-Fa-f-]{36})</uniqueid>"); return m.Success?m.Groups[1].Value:throw new Plain("Sunshine didn't give its ID. Try again in a moment."); }
    static async Task<bool> Until(int seconds,Func<Task<bool>> done) { var end=DateTime.UtcNow.AddSeconds(seconds); while(true) { if(await done())return true; if(DateTime.UtcNow>end)return false; await Task.Delay(700); } }

    // The wireless port changes after a restart of the Streamer, so it is looked up every time.
    static async Task<string> FindStreamer() {
        string? Listed(string list)=>list.Split('\n').Select(l=>l.Trim()).Where(l=>l.Contains("model:Google_TV_Streamer")&&System.Text.RegularExpressions.Regex.IsMatch(l,@"^\S+\s+device\s")).Select(l=>l.Split(' ','\t')[0]).FirstOrDefault();
        var tv=Listed(await Adb(null,"devices -l"));
        if(tv==null) {
            await Adb(null,"reconnect offline");
            // Only the Streamer seen before is contacted, never other devices on the network.
            string known=File.Exists(Remembered)?File.ReadAllText(Remembered).Trim():"";
            for(int i=0;i<4&&tv==null;i++) {
                if(known!="")foreach(var l in (await Adb(null,"mdns services")).Split('\n')) {
                    var p=l.Split('\t',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries);
                    if(p.Length>=3&&p[1].StartsWith("_adb-tls-connect")&&p[0].StartsWith(known,StringComparison.Ordinal))await Adb(null,"connect "+p[2]);
                }
                await Task.Delay(1500); tv=Listed(await Adb(null,"devices -l"));
            }
        }
        if(tv==null)throw new Plain("Can't reach the Google TV Streamer. Check that it's plugged in and on WiFi, with wireless debugging on.");
        var id=System.Text.RegularExpressions.Regex.Match(tv,@"^adb-[^-]+"); if(id.Success)File.WriteAllText(Remembered,id.Value);
        return tv;
    }
    static async Task<string> Adb(string? device,string args) {
        string exe=Path.Combine(Environment.GetEnvironmentVariable("ANDROID_HOME") is {Length:>0} h&&File.Exists(Path.Combine(h,@"platform-tools\adb.exe"))?h:@"C:\Android\Sdk",@"platform-tools\adb.exe");
        if(!File.Exists(exe))throw new Plain("adb.exe is missing: "+exe);
        // Waits for the program itself, not for the end of its output: the first call can leave adb's server running, which keeps the output open.
        using var p=Process.Start(new ProcessStartInfo(exe,(device==null?"":$"-s {device} ")+args){CreateNoWindow=true,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true})!;
        var text=new System.Text.StringBuilder(); p.OutputDataReceived+=(_,e)=>{lock(text)text.AppendLine(e.Data);}; p.ErrorDataReceived+=(_,e)=>{lock(text)text.AppendLine(e.Data);}; p.BeginOutputReadLine(); p.BeginErrorReadLine();
        for(int i=0;i<150&&!p.HasExited;i++)await Task.Delay(100);
        if(!p.HasExited) { p.Kill(); throw new Plain("The TV isn't answering. Try again in a moment."); }
        await Task.Delay(150); lock(text)return text.ToString();
    }
}

// A small message in the corner of the main screen. It never takes the keyboard away from what is open.
sealed class Status:Form
{
    readonly Label text=new(){Dock=DockStyle.Fill,ForeColor=Color.White,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(16,8,16,8),Font=new Font("Segoe UI",11)};
    public Status() {
        Text="TV Screen"; FormBorderStyle=FormBorderStyle.None; ShowInTaskbar=false; TopMost=true; BackColor=Color.FromArgb(38,28,24); StartPosition=FormStartPosition.Manual; Size=new Size(LogicalToDeviceUnits(380),LogicalToDeviceUnits(84));
        var a=Screen.PrimaryScreen!.WorkingArea; Location=new Point(a.Right-Width-20,a.Bottom-Height-20); Controls.Add(text);
    }
    protected override bool ShowWithoutActivation=>true;
    protected override CreateParams CreateParams { get { var c=base.CreateParams; c.ExStyle|=0x08000000|0x80; return c; } }
    public void Say(string s)=>text.Text=s;
    public void Fail(string s) { text.Text=s+"\n(click to close)"; Height=LogicalToDeviceUnits(130); var a=Screen.PrimaryScreen!.WorkingArea; Top=a.Bottom-Height-20; text.Click+=(_,_)=>Close(); var t=new System.Windows.Forms.Timer{Interval=30000}; t.Tick+=(_,_)=>Close(); t.Start(); }
}
