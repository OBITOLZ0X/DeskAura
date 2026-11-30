using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("DeskAura")]
[assembly: AssemblyDescription("DeskAura - Desktop Dock & Taskbar Studio")]
[assembly: AssemblyProduct("DeskAura")]
[assembly: AssemblyCompany("DeskAura")]
[assembly: AssemblyVersion("2.1.0.0")]
[assembly: AssemblyFileVersion("2.1.0.0")]

static class Program
{
    static string FindPythonW()
    {
        string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string[] candidates = new[]
        {
            Path.Combine(localApp, @"Python\pythoncore-3.15-64\pythonw.exe"),
            Path.Combine(localApp, @"Python\pythoncore-3.14-64\pythonw.exe"),
            Path.Combine(localApp, @"Python\pythoncore-3.13-64\pythonw.exe"),
            Path.Combine(localApp, @"Programs\Python\Python315\pythonw.exe"),
            Path.Combine(localApp, @"Programs\Python\Python314\pythonw.exe"),
            Path.Combine(localApp, @"Programs\Python\Python313\pythonw.exe"),
            Path.Combine(localApp, @"Programs\Python\Python312\pythonw.exe"),
        };
        foreach (string c in candidates)
        {
            if (File.Exists(c)) return c;
        }

        string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (string dir in pathEnv.Split(';'))
        {
            if (string.IsNullOrWhiteSpace(dir)) continue;
            try
            {
                string trimmed = dir.Trim();
                // Skip the Windows Store stub; a real pythonw.exe is preferred.
                if (trimmed.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                string pw = Path.Combine(trimmed, "pythonw.exe");
                if (File.Exists(pw)) return pw;
            }
            catch { }
        }

        try
        {
            var psi = new ProcessStartInfo("py.exe", "-c \"import sys, os; p=os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'); print(p if os.path.exists(p) else sys.executable)\"")
            {
                UseShellExecute = false,
                RedirectStandardOutput = true,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
            using (var proc = Process.Start(psi))
            {
                string outStr = proc.StandardOutput.ReadToEnd().Trim();
                proc.WaitForExit(3000);
                if (!string.IsNullOrEmpty(outStr) && File.Exists(outStr))
                    return outStr;
            }
        }
        catch { }

        return "pythonw.exe";
    }

    [STAThread]
    static void Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string script = Path.Combine(baseDir, "deskaura.py");
        if (!File.Exists(script))
        {
            MessageBox.Show("deskaura.py was not found next to DeskAura.exe.", "DeskAura", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }

        string pythonw = FindPythonW();
        string extraArgs = args.Length > 0 ? " " + string.Join(" ", Array.ConvertAll(args, a => "\"" + a + "\"")) : "";

        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = pythonw,
                Arguments = "\"" + script + "\"" + extraArgs,
                WorkingDirectory = baseDir,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
            Process.Start(psi);
        }
        catch (Exception ex)
        {
            MessageBox.Show("Failed to launch DeskAura:\n" + ex.Message, "DeskAura", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
