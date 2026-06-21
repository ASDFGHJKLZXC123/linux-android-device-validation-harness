# Architecture Graph

This chart shows the current code architecture for the Linux/Android Device Validation Automation Harness.

```mermaid
flowchart TD
    User([User / Engineer])

    CLI["validator/cli.py<br/>CLI commands:<br/>run-linux, run-android, run-all"]
    Runner["validator/runner.py<br/>Orchestration:<br/>load config, create output dirs,<br/>dispatch checks, write reports"]

    Configs["configs/*.yaml<br/>Linux thresholds, services,<br/>ADB serial, log patterns"]
    Command["validator/command.py<br/>Subprocess wrapper:<br/>stdout, stderr, return code,<br/>timeout, missing command handling"]
    Models["validator/models.py<br/>CheckResult, ValidationReport,<br/>ArtifactRef, LogFinding"]

    LinuxChecks["validator/checks/linux_checks.py<br/>uname, os-release, meminfo,<br/>disk, route, DNS, services, dmesg"]
    AndroidChecks["validator/checks/android_adb_checks.py<br/>adb devices, getprop, df,<br/>Settings smoke test, logcat"]
    CppCheck["validator/checks/cpp_diag_check.py<br/>Runs cpp_diag binary<br/>Parses diagnostic JSON"]
    LogParsers["validator/checks/log_parsers.py<br/>Shared pattern scanning<br/>Linux dmesg + Android logcat"]

    CppDiag["cpp_diag/main.cpp<br/>C++17 diagnostic CLI:<br/>CPU, page size, memory,<br/>temp write/read/delete test"]
    CMake["cpp_diag/CMakeLists.txt<br/>Builds cpp_diag target"]

    JsonReport["validator/reports/json_report.py<br/>report.json"]
    MdReport["validator/reports/markdown_report.py<br/>report.md"]
    Artifacts["reports/&lt;run&gt;/artifacts/<br/>Raw command outputs"]

    Tests["tests/<br/>pytest coverage for CLI,<br/>checks, parsers, reports, config,<br/>C++ diagnostic integration"]
    CI[".github/workflows/tests.yml<br/>Ruff, pytest, CMake build"]

    ExternalLinux["Linux host / Ubuntu VM<br/>uname, /proc, df, ip,<br/>getent, systemctl, dmesg"]
    ExternalAndroid["Android emulator/device<br/>ADB shell, getprop,<br/>logcat, input, am start"]

    User --> CLI
    CLI --> Runner

    Runner --> Configs
    Runner --> Command
    Runner --> Models
    Runner --> LinuxChecks
    Runner --> AndroidChecks
    Runner --> CppCheck
    Runner --> JsonReport
    Runner --> MdReport
    Runner --> Artifacts

    LinuxChecks --> Command
    LinuxChecks --> LogParsers
    LinuxChecks --> ExternalLinux

    AndroidChecks --> Command
    AndroidChecks --> LogParsers
    AndroidChecks --> ExternalAndroid

    CppCheck --> Command
    CppCheck --> CppDiag
    CMake --> CppDiag

    JsonReport --> Models
    MdReport --> Models

    Tests --> CLI
    Tests --> LinuxChecks
    Tests --> AndroidChecks
    Tests --> LogParsers
    Tests --> CppCheck
    Tests --> JsonReport
    Tests --> MdReport

    CI --> Tests
    CI --> CMake
```

## Runtime Flow

```mermaid
sequenceDiagram
    actor User
    participant CLI as validator.cli
    participant Runner as validator.runner
    participant Checks as Check modules
    participant Command as CommandRunner
    participant Target as Linux / Android / cpp_diag
    participant Reports as Report writers

    User->>CLI: run-linux / run-android / run-all
    CLI->>Runner: execute selected validation target
    Runner->>Runner: load YAML config
    Runner->>Runner: create reports/<run>/artifacts
    Runner->>Checks: run target checks
    Checks->>Command: execute commands
    Command->>Target: uname / adb / cpp_diag / etc.
    Target-->>Command: stdout, stderr, exit code
    Command-->>Checks: CommandResult
    Checks-->>Runner: CheckResult list + metadata
    Runner->>Reports: write report.json and report.md
    Reports-->>Runner: report paths
    Runner-->>CLI: ValidationReport
    CLI-->>User: overall status + report paths
```

