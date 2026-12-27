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
        if(args.Contains("--watch")) { if(TvOn()) { Report("connected"); Watch(); } return; } // takes over the watching when the TV is already on
        ApplicationConfiguration.Initialize();
        using var busy=new Mutex(false,"TvScreen.Busy");
        bool mine; try { mine=busy.WaitOne(0); } catch(AbandonedMutexException) { mine=true; }
        if(!mine)return; // a start or stop is already running and shows its own window
        ui=new Status(); bool watch=false, held=true;
        void Release() { if(held) { held=false; busy.ReleaseMutex(); } }
        ui.Shown+=async (_,_)=>{
            try {
                bool on=args.Contains("--stop")||!args.Contains("--start")&&TvOn();
                if(on) { Report("stopping"); await Stop(); Report("off"); } else { watch=true; Report("starting"); await Start(); Report("connected",note); } // also watched after a failed start, so Sunshine is never left running
                await Task.Delay(1500); ui.Close();
            } catch(Exception ex) { string why=ex is Plain?ex.Message:"Something went wrong: "+ex.Message; Write("Failed: "+why); Report("error",why); watch=true; Release(); ui.Fail(why); }
        };
        Application.Run(ui);
        Release();
        if(watch)Watch();
    }

    sealed class Plain(string message):Exception(message);
    static void Write(string s) { try { if(File.Exists(Log)&&new FileInfo(Log).Length>200_000)File.Delete(Log); File.AppendAllText(Log,$"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {s}\r\n"); } catch(IOException) {} }
    // What Monitor Dock shows next to the clock: off, starting, connected, stopping or error, with the reason.
    static string state="";
    static void Report(string now,string text="") {
        state=now; string file=Path.Combine(AppContext.BaseDirectory,"status.json"), temp=file+"."+Environment.ProcessId;
        try { File.WriteAllText(temp,System.Text.Json.JsonSerializer.Serialize(new { state=now,text,pid=Environment.ProcessId,at=DateTime.UtcNow })); File.Move(temp,file,true); } catch(Exception ex) when(ex is IOException or UnauthorizedAccessException) { Write("Status: "+ex.Message); }
    }
    static void Say(string s) { Write(s); ui.Say(s); }

    static async Task Start() {
        Say("Finding the TV…");
        var recording=Recording(); string tv=await FindStreamer();
        if(await recording)throw new Plain("TV busy: the antenna recorder is using it. Try again when the recording ends.");
        if(!TvOn()) { ClearTv(); File.WriteAllText(Layout,Screens.Save()); }
        Say("Starting Sunshine…");
        var input=ToHdmi1();
        await Service_(true);
        await Adb(tv,"shell input keyevent KEYCODE_WAKEUP");
        if(!await Until(60,SunshineAnswers))throw new Plain("Sunshine started but isn't answering. Click the button again in a minute.");
        Say("Opening the TV screen…");
        // Moonlight's own shortcut entry: it goes straight into the Desktop stream.
        string o=await Adb(tv,$"shell am start -n {Moonlight}/.ShortcutTrampoline --es UUID {await PcId()} --es AppName Desktop");
        if(o.Contains("Error"))throw new Plain("The TV wouldn't open Moonlight.");
        if(!await Until(75,()=>Task.FromResult(TvOn())))throw new Plain("The TV didn't connect. Look at the TV for a message from Moonlight, then click the button again.");
        note=await input;
        Say(note==""?"The TV screen is on":"The TV screen is on. "+note);
    }

    // Puts the TV on HDMI 1, where the Streamer is, with the remote's own HDMI 1 button (243), and looks whether it worked. The TV serves one adb
    // connection at a time, shared with the recorder and the tablet remote, so it is let go right after. Its address is in tv.txt, never in the code.
    static string note="";
    static async Task<string> ToHdmi1() {
        const string byHand="Switch the TV to HDMI 1 by hand.";
        string file=Path.Combine(AppContext.BaseDirectory,"tv.txt"); if(!File.Exists(file)) { Write("No tv.txt, so the input is not switched"); return byHand; }
        string tv=File.ReadAllText(file).Trim(); bool mine=false;
        try {
            if(!(await Adb(null,"devices")).Contains(tv)) { mine=true; for(int i=0;i<3&&!(await Adb(null,"connect "+tv)).Contains("connected to");i++)await Task.Delay(1500); }
            const string look="shell \"dumpsys power | grep mWakefulness=; dumpsys window | grep mCurrentFocus\"";
            string now=await Adb(tv,look); if(!now.Contains("mWakefulness=")) { Write("The TV doesn't answer: "+now.Trim()); return byHand; }
            if(!now.Contains("mWakefulness=Awake")) { await Adb(tv,"shell input keyevent 224"); await Task.Delay(6000); now=await Adb(tv,look); }
            for(int press=0;press<2&&!now.Contains("inputpreference");press++) {
                await Adb(tv,"shell input keyevent 243");
                for(int i=0;i<5&&!now.Contains("inputpreference");i++) { await Task.Delay(1500); now=await Adb(tv,look); }
                Write(now.Contains("inputpreference")?"TV switched to HDMI 1":"The TV did not switch to HDMI 1");
            }
            return now.Contains("inputpreference")?"":byHand;
        } catch(Plain ex) { Write("TV input: "+ex.Message); return byHand; }
        finally { if(mine)try { await Adb(null,"disconnect "+tv); } catch(Plain) {} }
    }

    // The antenna recorder runs on the home server and switches the TV to the antenna. No answer from the server counts as not recording.
    static async Task<bool> Recording() {
        try {
            using var p=Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,@"OpenSSH\ssh.exe"),"-o BatchMode=yes -o ConnectTimeout=4 templarserver \"pgrep -fc '[r]ecord_channel[.]py'\""){CreateNoWindow=true,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardInput=true})!;
            p.StandardInput.Close(); var text=p.StandardOutput.ReadToEndAsync(); if(await Task.WhenAny(text,Task.Delay(8000))!=text) { p.Kill(); Write("The server didn't say whether it is recording"); return false; }
            if(!int.TryParse((await text).Trim(),out int n)) { Write("The server didn't say whether it is recording"); return false; } return n>0;
        } catch(Exception ex) when(ex is System.ComponentModel.Win32Exception or InvalidOperationException) { Write("Recorder check: "+ex.Message); return false; }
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

    // Runs while the TV is on, so the dock's icon follows what really happens, and stops Sunshine a minute after the TV leaves.
    static void Watch() {
        DateTime? gone=null; string left="";
        while(true) {
            Thread.Sleep(2000);
            if(TvOn()) { gone=null; if(state!="connected")Alone(()=>Report("connected",note)); continue; }
            using(var s=new ServiceController(Service))if(s.Status is ServiceControllerStatus.Stopped or ServiceControllerStatus.StopPending) { if(state!="error")Alone(()=>Report("off",left)); return; }
            if(gone==null) {
                gone=DateTime.UtcNow;
                if(state=="connected") {
                    bool busy=Recording().GetAwaiter().GetResult(); left=$"The TV left at {DateTime.Now:h:mm tt}";
                    if(!Alone(()=>{ Write(left+(busy?", the recorder is using it":"")); if(busy)Report("error","TV busy: the antenna recorder took it"); else Report("off",left); }))return;
                }
            }
            if(DateTime.UtcNow-gone<TimeSpan.FromSeconds(60))continue;
            Alone(()=>{ try { Write("No TV for a minute, stopping Sunshine"); Service_(false).GetAwaiter().GetResult(); ClearTv(); if(state!="error")Report("off",left); } catch(Exception ex) { Write("Stop after disconnect: "+ex.Message); Report("error",ex.Message); } });
            return;
        }
    }
    // False when the button was just pressed: that run decides, and reports.
    static bool Alone(Action act) {
        using var busy=new Mutex(false,"TvScreen.Busy"); bool mine; try { mine=busy.WaitOne(0); } catch(AbandonedMutexException) { mine=true; }
        if(!mine)return false; try { act(); } finally { busy.ReleaseMutex(); } return true;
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
