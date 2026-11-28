// Read-only local TCP/UDP table collector. No packets are captured.
use std::process::{Command, Stdio};
fn main() {
    let root = std::env::var_os("SystemRoot").unwrap_or_else(|| r"C:\Windows".into());
    let executable = std::path::PathBuf::from(root).join("System32").join("netstat.exe");
    let result = Command::new(executable).args(["-a","-n","-o"]).stdin(Stdio::null()).output();
    match result {
        Ok(out) if out.status.success() => {
            let raw = String::from_utf8_lossy(&out.stdout);
            for line in raw.lines() {
                let p: Vec<&str> = line.split_whitespace().collect();
                if p.len() >= 5 && p[0].eq_ignore_ascii_case("TCP") && p[4].parse::<u32>().is_ok() {
                    println!("TCP\t{}\t{}\t{}\t{}", p[1], p[2], p[3], p[4]);
                } else if p.len() >= 4 && p[0].eq_ignore_ascii_case("UDP") && p[3].parse::<u32>().is_ok() {
                    println!("UDP\t{}\t{}\tBOUND\t{}", p[1], p[2], p[3]);
                }
            }
        }
        _ => { eprintln!("netstat_failed"); std::process::exit(1); }
    }
}
