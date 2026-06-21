import sys

from validator.command import CommandRunner, SshCommandRunner


def test_command_runner_captures_successful_command():
    result = CommandRunner().run([sys.executable, "-c", "print('ok')"])

    assert result.ok
    assert result.stdout.strip() == "ok"
    assert result.returncode == 0


def test_command_runner_reports_missing_command():
    result = CommandRunner().run(["definitely-not-a-real-command-for-this-project"])

    assert not result.ok
    assert result.returncode == 127
    assert result.stderr


def test_ssh_command_runner_builds_configured_prefix():
    runner = SshCommandRunner(
        host="127.0.0.1",
        user="ubuntu",
        port=2222,
        identity_file="/tmp/key",
        options={"StrictHostKeyChecking": "no"},
    )

    assert runner._ssh_prefix() == [
        "ssh",
        "-p",
        "2222",
        "-i",
        "/tmp/key",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "StrictHostKeyChecking=no",
        "ubuntu@127.0.0.1",
    ]
