// Windows process snapshot. Command lines never leave this collector.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using System.Management;
using System.Web.Script.Serialization;

public class ProcessCollector {
  static string Str(object o) { return o == null ? "" : Convert.ToString(o, CultureInfo.InvariantCulture); }
  static bool Has(string text, params string[] words) {
    foreach (string w in words) if (text.IndexOf(w, StringComparison.OrdinalIgnoreCase) >= 0) return true;
    return false;
  }
  static string[] NodeArgs(string command, string name) {
    if (!name.Equals("node.exe",StringComparison.OrdinalIgnoreCase) && !name.Equals("node",StringComparison.OrdinalIgnoreCase)) return new string[0];
    var parts = new List<string>();
    foreach (Match match in Regex.Matches(command,"\"[^\"\r\n]*\"|[^\\s\"]+")) parts.Add(match.Value.Trim('"'));
    return parts.ToArray();
  }
  static bool ExactPath(string actual, string expected) {
    try { return !String.IsNullOrEmpty(expected) && Path.IsPathRooted(actual) && Path.GetFullPath(actual).Equals(Path.GetFullPath(expected),StringComparison.OrdinalIgnoreCase); }
    catch { return false; }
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
            string command = Str(item["CommandLine"]);
            string executable = Str(item["ExecutablePath"]);
            string text = command + " " + executable;
            bool tunnel = Has(name,"cloudflared","ngrok","ssh.exe","frpc","chisel","tailscale","inlets","bore.exe","localtunnel");
            bool engine = Has(name,"java.exe","javaw.exe","ghidra","rizin","frida","x64dbg","python.exe","pythonw.exe","node.exe");
            string[] parts = NodeArgs(command,name);
            string script = parts.Length > 1 ? parts[1] : "";
            string scriptName = script.Substring(script.LastIndexOfAny(new char[] { '\\', '/' }) + 1);
            bool daemon = scriptName.Equals("rea_persistent_daemon.cjs",StringComparison.OrdinalIgnoreCase);
            string proxyClient = parts.Length > 2 && scriptName.Equals("rea_proxy.cjs",StringComparison.OrdinalIgnoreCase) ? parts[2].ToLowerInvariant() : "";
            bool proxy = proxyClient == "chatgpt" || proxyClient == "claude" || proxyClient == "codex";
            bool worker = Has(text,"rea_worker","worker_guardian","reconcile_worker","analysis_manager");
            bool verifiedDaemon = daemon && ExactPath(script,expectedDaemon);
            string client = proxy ? proxyClient : (daemon || (tunnel && Has(text,"rea-windows-tunnel")) || Has(text,"rea_chatgpt") ? "chatgpt" : "");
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
              {"pid",pid},{"ppid",ppid},{"name",name},{"rea_hint",rea},{"tunnel_hint",tunnel},{"engine_hint",engine},{"service_hint",Has(text,"rea_mcp_mux","rea_chatgpt","bridge.js","rea_analysis_manager","rea_persistent_daemon.cjs","rea_proxy.cjs")},{"worker_hint",worker},{"java_path",Has(name,"java.exe","javaw.exe")?executable:""},{"daemon_hint",daemon},{"daemon_verified_path",verifiedDaemon},{"proxy_hint",proxy},{"client_hint",client},{"claude_parent",name.Equals("claude.exe",StringComparison.OrdinalIgnoreCase)},{"codex_parent",name.Equals("codex.exe",StringComparison.OrdinalIgnoreCase) || name.Equals("codex",StringComparison.OrdinalIgnoreCase)},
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
