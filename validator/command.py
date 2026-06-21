from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def display_command(self) -> str:
        return " ".join(self.command)


class CommandRunner:
    def __init__(
        self,
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.cwd = Path(cwd) if cwd else None
        self.env = dict(env) if env else None

    def run(self, command: Sequence[str], timeout: int = 30) -> CommandResult:
        started = time.monotonic()
        command_list = [str(part) for part in command]
        try:
            completed = subprocess.run(
                command_list,
                cwd=self.cwd,
                env=self.env,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            return CommandResult(
                command=command_list,
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=completed.stderr,
                duration_seconds=time.monotonic() - started,
            )
        except FileNotFoundError as exc:
            return CommandResult(
                command=command_list,
                returncode=127,
                stdout="",
                stderr=str(exc),
                duration_seconds=time.monotonic() - started,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode(errors="replace")
            return CommandResult(
                command=command_list,
                returncode=124,
                stdout=stdout,
                stderr=f"Timed out after {timeout}s\n{stderr}".strip(),
                duration_seconds=time.monotonic() - started,
            )


class SshCommandRunner(CommandRunner):
    def __init__(
        self,
        host: str,
        user: str | None = None,
        port: int | str | None = None,
        identity_file: str | Path | None = None,
        options: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__()
        self.host = host
        self.user = user
        self.port = str(port) if port else None
        self.identity_file = str(identity_file) if identity_file else None
        self.options = dict(options or {})

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "SshCommandRunner":
        ssh_config = config.get("ssh", {})
        if not isinstance(ssh_config, Mapping):
            raise ValueError("`ssh` config must be a mapping.")
        host = str(ssh_config.get("host") or "").strip()
        if not host:
            raise ValueError("`ssh.host` is required for SSH targets.")
        return cls(
            host=host,
            user=str(ssh_config.get("user") or "").strip() or None,
            port=ssh_config.get("port"),
            identity_file=str(ssh_config.get("identity_file") or "").strip() or None,
            options=ssh_config.get("options") if isinstance(ssh_config.get("options"), Mapping) else None,
        )

    def run(self, command: Sequence[str], timeout: int = 30) -> CommandResult:
        return super().run([*self._ssh_prefix(), *[str(part) for part in command]], timeout=timeout)

    def _ssh_prefix(self) -> list[str]:
        prefix = ["ssh"]
        if self.port:
            prefix.extend(["-p", self.port])
        if self.identity_file:
            prefix.extend(["-i", self.identity_file])
        merged_options = {"BatchMode": "yes", "ConnectTimeout": "10", **self.options}
        for key, value in merged_options.items():
            prefix.extend(["-o", f"{key}={value}"])
        destination = f"{self.user}@{self.host}" if self.user else self.host
        prefix.append(destination)
        return prefix
