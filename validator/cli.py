from __future__ import annotations

import argparse
from pathlib import Path

from validator.reports.dashboard import write_dashboard
from validator.runner import run_all, run_android, run_linux, run_linux_ssh, run_qemu_arm64, run_raspberry_pi, run_windows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Linux/Android device validation harness")
    subparsers = parser.add_subparsers(dest="command", required=True)

    linux_parser = subparsers.add_parser("run-linux", help="Run local Linux validation checks")
    linux_parser.add_argument("--config", default="configs/linux_local.yaml", help="Linux YAML config path")
    linux_parser.add_argument("--out", default="reports/linux-run", help="Output report directory")

    linux_ssh_parser = subparsers.add_parser("run-linux-ssh", help="Run Linux validation checks over SSH")
    linux_ssh_parser.add_argument("--config", default="configs/linux_ssh.yaml", help="SSH Linux YAML config path")
    linux_ssh_parser.add_argument("--out", default="reports/linux-ssh-run", help="Output report directory")

    qemu_parser = subparsers.add_parser("run-qemu-arm64", help="Run ARM64 QEMU guest validation over SSH")
    qemu_parser.add_argument("--config", default="configs/qemu_arm64.yaml", help="QEMU ARM64 YAML config path")
    qemu_parser.add_argument("--out", default="reports/qemu-arm64-run", help="Output report directory")

    pi_parser = subparsers.add_parser("run-raspberry-pi", help="Run Raspberry Pi validation over SSH")
    pi_parser.add_argument("--config", default="configs/raspberry_pi.yaml", help="Raspberry Pi YAML config path")
    pi_parser.add_argument("--out", default="reports/raspberry-pi-run", help="Output report directory")

    android_parser = subparsers.add_parser("run-android", help="Run Android ADB validation checks")
    android_parser.add_argument("--config", default="configs/android_emulator.yaml", help="Android YAML config path")
    android_parser.add_argument("--out", default="reports/android-run", help="Output report directory")

    windows_parser = subparsers.add_parser("run-windows", help="Run basic Windows validation checks")
    windows_parser.add_argument("--config", default="configs/windows_basic.yaml", help="Windows YAML config path")
    windows_parser.add_argument("--out", default="reports/windows-run", help="Output report directory")

    all_parser = subparsers.add_parser("run-all", help="Run Linux and Android validation checks")
    all_parser.add_argument("--out", default="reports/full-run", help="Output root directory")

    dashboard_parser = subparsers.add_parser("render-dashboard", help="Render an HTML dashboard from report.json files")
    dashboard_parser.add_argument("--reports-dir", default="reports", help="Directory to scan for report.json files")
    dashboard_parser.add_argument("--out", default=None, help="Dashboard output path; defaults to <reports-dir>/index.html")

    args = parser.parse_args(argv)

    if args.command == "run-linux":
        report = run_linux(args.config, args.out)
        overall_status = report.summary()["overall_status"]
        _print_report_paths(Path(args.out), overall_status)
        return _exit_code(overall_status)
    if args.command == "run-linux-ssh":
        report = run_linux_ssh(args.config, args.out)
        overall_status = report.summary()["overall_status"]
        _print_report_paths(Path(args.out), overall_status)
        return _exit_code(overall_status)
    if args.command == "run-qemu-arm64":
        report = run_qemu_arm64(args.config, args.out)
        overall_status = report.summary()["overall_status"]
        _print_report_paths(Path(args.out), overall_status)
        return _exit_code(overall_status)
    if args.command == "run-raspberry-pi":
        report = run_raspberry_pi(args.config, args.out)
        overall_status = report.summary()["overall_status"]
        _print_report_paths(Path(args.out), overall_status)
        return _exit_code(overall_status)
    if args.command == "run-android":
        report = run_android(args.config, args.out)
        overall_status = report.summary()["overall_status"]
        _print_report_paths(Path(args.out), overall_status)
        return _exit_code(overall_status)
    if args.command == "run-windows":
        report = run_windows(args.config, args.out)
        overall_status = report.summary()["overall_status"]
        _print_report_paths(Path(args.out), overall_status)
        return _exit_code(overall_status)
    if args.command == "run-all":
        reports = run_all(args.out)
        for child in ("linux-run", "android-run"):
            print(f"Wrote {Path(args.out) / child / 'report.md'}")
            print(f"Wrote {Path(args.out) / child / 'report.json'}")
            print(f"Wrote {Path(args.out) / child / 'report.html'}")
        print(f"Wrote {Path(args.out) / 'index.html'}")
        return 1 if any(report.summary()["overall_status"] == "FAIL" for report in reports) else 0
    if args.command == "render-dashboard":
        path = write_dashboard(args.reports_dir, args.out)
        print(f"Wrote {path}")
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


def _print_report_paths(out_dir: Path, overall_status: str) -> None:
    print(f"Overall status: {overall_status}")
    print(f"Wrote {out_dir / 'report.md'}")
    print(f"Wrote {out_dir / 'report.json'}")
    print(f"Wrote {out_dir / 'report.html'}")
    print(f"Wrote {_dashboard_path(out_dir)}")


def _exit_code(overall_status: str) -> int:
    return 1 if overall_status == "FAIL" else 0


def _dashboard_path(out_dir: Path) -> Path:
    if out_dir.name.endswith("-run"):
        return out_dir.parent / "index.html"
    return out_dir / "index.html"


if __name__ == "__main__":
    raise SystemExit(main())
