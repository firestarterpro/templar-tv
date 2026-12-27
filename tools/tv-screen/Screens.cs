using System.Runtime.InteropServices;
namespace TvScreen;

// Which screens are on, and where they sit. The TV is the virtual display (monitor id MTT1337).
static class Screens
{
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Mode { [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Name; public ushort Spec,Driver,Size,Extra; public uint Fields; public int X,Y; public uint Turn,Fixed; public short Color,Duplex,YRes,TT,Collate; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Form; public ushort Log; public uint Bits,W,H,Flags,Hz,I1,I2,I3,I4,I5,I6,I7,I8; }
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Device { public int Size; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Name; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=128)] public string Text; public uint Flags; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=128)] public string Id; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=128)] public string Key; }
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool EnumDisplaySettingsW(string d,int m,ref Mode o);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool EnumDisplayDevicesW(string? d,uint i,ref Device o,uint f);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int ChangeDisplaySettingsExW(string d,ref Mode m,IntPtr h,uint f,IntPtr p);
    [DllImport("user32.dll",CharSet=CharSet.Unicode,EntryPoint="ChangeDisplaySettingsExW")] static extern int Apply(string? d,IntPtr m,IntPtr h,uint f,IntPtr p);

    static List<(string Name,string Id,Mode M)> Active() {
        var l=new List<(string,string,Mode)>();
        for(uint i=0;;i++) {
            var a=new Device{Size=Marshal.SizeOf<Device>()}; if(!EnumDisplayDevicesW(null,i,ref a,0))return l; if((a.Flags&1)==0)continue;
            var mon=new Device{Size=Marshal.SizeOf<Device>()}; if(!EnumDisplayDevicesW(a.Name,0,ref mon,1))continue; // 1: the full device path, which tells two equal monitors apart
            var m=new Mode{Size=(ushort)Marshal.SizeOf<Mode>()}; if(EnumDisplaySettingsW(a.Name,-1,ref m)&&m.W>0)l.Add((a.Name,mon.Id,m));
        }
    }
    static bool Tv(string id)=>id.Contains("MTT1337",StringComparison.OrdinalIgnoreCase);

    [StructLayout(LayoutKind.Sequential)] struct PathInfo { public uint SrcLow; public int SrcHigh; public uint SrcId,SrcMode,SrcFlags; public uint DstLow; public int DstHigh; public uint DstId,DstMode,Tech,Rotation,Scaling,HzN,HzD,Order; public int Available; public uint DstFlags,Flags; }
    [StructLayout(LayoutKind.Sequential,Size=64)] struct ModeInfo { public uint Type,Id; }
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Target { public uint Type,Size,Low; public int High; public uint Id,Flags,Tech; public ushort Maker,Product; public uint Connector; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=64)] public string Name; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=128)] public string Path; }
    [DllImport("user32.dll")] static extern int GetDisplayConfigBufferSizes(uint f,out uint p,out uint m);
    [DllImport("user32.dll")] static extern int QueryDisplayConfig(uint f,ref uint p,[Out] PathInfo[] ps,ref uint m,[Out] ModeInfo[] ms,IntPtr t);
    [DllImport("user32.dll")] static extern int SetDisplayConfig(uint p,PathInfo[] ps,uint m,ModeInfo[] ms,uint f);
    [DllImport("user32.dll")] static extern int DisplayConfigGetDeviceInfo(ref Target t);
    // Without the TV, Windows may keep the virtual screen on as a copy of the laptop's. Then the TV would only show that copy,
    // so the virtual screen is switched off and Sunshine turns it on again as a screen of its own.
    internal static string TvOff() {
        if(GetDisplayConfigBufferSizes(2,out var pn,out var mn)!=0)return ""; var ps=new PathInfo[pn]; var ms=new ModeInfo[mn];
        if(QueryDisplayConfig(2,ref pn,ps,ref mn,ms,IntPtr.Zero)!=0)return "";
        var keep=ps.Take((int)pn).Where(p=>{ var t=new Target{Type=2,Size=(uint)Marshal.SizeOf<Target>(),Low=p.DstLow,High=p.DstHigh,Id=p.DstId}; return DisplayConfigGetDeviceInfo(ref t)!=0||!Tv(t.Path??""); }).ToArray();
        if(keep.Length==0||keep.Length==pn)return "";
        return $"Virtual screen switched off, result {SetDisplayConfig((uint)keep.Length,keep,mn,ms,0x80|0x20|0x200|0x400)}";
    }
    internal static string Save()=>string.Join("\n",Active().Where(s=>!Tv(s.Id)).Select(s=>$"{s.Id}|{s.M.X}|{s.M.Y}|{s.M.W}|{s.M.H}|{s.M.Turn}"));
    // Only when exactly the same screens are on as when it was saved, and only if something moved.
    internal static string Restore(string saved) {
        var want=saved.Split('\n',StringSplitOptions.RemoveEmptyEntries).Select(l=>l.Split('|')).Where(p=>p.Length==6).ToDictionary(p=>p[0],p=>p.Skip(1).Select(int.Parse).ToArray());
        var now=Active(); if(now.Count!=want.Count||now.Any(s=>!want.ContainsKey(s.Id)))return "";
        var moved=now.Where(s=>{var w=want[s.Id];return s.M.X!=w[0]||s.M.Y!=w[1]||s.M.W!=w[2]||s.M.H!=w[3]||s.M.Turn!=w[4];}).ToList(); if(moved.Count==0)return "";
        foreach(var s in now) { var w=want[s.Id]; var m=s.M; m.X=w[0]; m.Y=w[1]; m.W=(uint)w[2]; m.H=(uint)w[3]; m.Turn=(uint)w[4]; m.Fields=0x20|0x80|0x80000|0x100000; ChangeDisplaySettingsExW(s.Name,ref m,IntPtr.Zero,0x10000001|(w[0]==0&&w[1]==0?0x10u:0),IntPtr.Zero); }
        return $"{moved.Count} moved, result {Apply(null,IntPtr.Zero,IntPtr.Zero,0,IntPtr.Zero)}";
    }
}
