from validator import cli


class DummyReport:
    def __init__(self, status):
        self.status = status

    def summary(self):
        return {"overall_status": self.status}


def test_run_linux_returns_nonzero_when_report_fails(monkeypatch):
    monkeypatch.setattr(cli, "run_linux", lambda config, out: DummyReport("FAIL"))

    assert cli.main(["run-linux", "--config", "config.yaml", "--out", "out"]) == 1


def test_run_android_returns_zero_when_report_warns(monkeypatch):
    monkeypatch.setattr(cli, "run_android", lambda config, out: DummyReport("WARN"))

    assert cli.main(["run-android", "--config", "config.yaml", "--out", "out"]) == 0


def test_run_windows_returns_nonzero_when_report_fails(monkeypatch):
    monkeypatch.setattr(cli, "run_windows", lambda config, out: DummyReport("FAIL"))

    assert cli.main(["run-windows", "--config", "config.yaml", "--out", "out"]) == 1


def test_run_linux_ssh_returns_zero_when_report_passes(monkeypatch):
    monkeypatch.setattr(cli, "run_linux_ssh", lambda config, out: DummyReport("PASS"))

    assert cli.main(["run-linux-ssh", "--config", "config.yaml", "--out", "out"]) == 0


def test_render_dashboard_command_writes_dashboard(monkeypatch, tmp_path):
    expected = tmp_path / "index.html"
    monkeypatch.setattr(cli, "write_dashboard", lambda reports_dir, out: expected)

    assert cli.main(["render-dashboard", "--reports-dir", "reports", "--out", str(expected)]) == 0
