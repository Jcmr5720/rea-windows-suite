// Windows process snapshot. Command lines never leave this collector.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Management;
using System.Web.Script.Serialization;

public class ProcessCollector {
  static string Str(object o) { return o == null ? "" : Convert.ToString(o, CultureInfo.InvariantCulture); }
  static bool Has(string text, params string[] words) {
    foreach (string w in words) if (text.IndexOf(w, StringComparison.OrdinalIgnoreCase) >= 0) return true;
    return false;
  }
  public static int Main(string[] args) {
    Console.OutputEncoding = System.Text.Encoding.UTF8;
    string expectedDaemon = args.Length > 0 ? args[0] : "";
    try {
      var rows = new List<Dictionary<string, object>>();
      using (var search = new ManagementObjectSearcher("SELECT ProcessId,ParentProcessId,Name,CommandLine,ExecutablePath FROM Win32_Process"))
      using (var result = search.Get()) {
        foreach (ManagementObject item in result) {
          using (item) {
            int pid = Convert.ToInt32(item["ProcessId"]);
            int ppid = Convert.ToInt32(item["ParentProcessId"]);
            string name = Str(item["Name"]);
            string text = Str(item["CommandLine"]) + " " + Str(item["ExecutablePath"]);
            bool tunnel = Has(name,"cloudflared","ngrok","ssh.exe","frpc","chisel","tailscale","inlets","bore.exe","localtunnel");
            bool engine = Has(name,"java.exe","javaw.exe","ghidra","rizin","frida","x64dbg","python.exe","pythonw.exe","node.exe");
            bool daemon = Has(text,"rea_persistent_daemon.cjs") && Has(name,"node");
            bool proxy = Has(text,"rea_proxy.cjs") && Has(name,"node");
            bool verifiedDaemon = daemon && !String.IsNullOrEmpty(expectedDaemon) && Has(text,expectedDaemon);
            string client = daemon || (tunnel && Has(text,"rea-windows-tunnel")) || Has(text,"rea_chatgpt") || (proxy && Has(text,"chatgpt")) ? "chatgpt" : proxy && Has(text,"claude") ? "claude" : "";
            bool rea = (daemon || proxy || Has(text,"rea_mcp_mux","rea_chatgpt","rea_worker","rea_analysis_manager","rea_reconcile_worker","rea_worker_guardian","rea-windows-tunnel","rea_mcp_windows","a1_rea","rea_emulador")) &&
              (tunnel || engine || Has(name,"rea","powershell","pwsh","cmd.exe","python","node"));
            if (Has(text,"REA-Monitor","ProcessCollector.exe","monitor.py")) rea = false;
            object cpu = null, bytes = null, started = null;
            try {
              using (var p = Process.GetProcessById(pid)) {
                cpu = p.TotalProcessorTime.TotalSeconds;
                bytes = p.WorkingSet64;
                started = p.StartTime.ToUniversalTime().ToString("o");
              }
            } catch {}
            rows.Add(new Dictionary<string,object> {
              {"pid",pid},{"ppid",ppid},{"name",name},{"rea_hint",rea},{"tunnel_hint",tunnel},{"engine_hint",engine},{"service_hint",Has(text,"rea_mcp_mux","rea_chatgpt","bridge.js","rea_analysis_manager","rea_persistent_daemon.cjs","rea_proxy.cjs")},{"daemon_hint",daemon},{"daemon_verified_path",verifiedDaemon},{"proxy_hint",proxy},{"client_hint",client},{"claude_parent",name.Equals("claude.exe",StringComparison.OrdinalIgnoreCase)},
              {"cpu_seconds",cpu},{"memory_bytes",bytes},{"started_at",started}
            });
          }
        }
      }
      var serializer = new JavaScriptSerializer(); serializer.MaxJsonLength = 16*1024*1024;
      Console.WriteLine(serializer.Serialize(rows)); return 0;
    } catch(Exception e) {
      Console.Error.WriteLine(e.GetType().Name); return 1;
    }
  }
}
