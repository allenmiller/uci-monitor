
"""Live capture of UniFi Inform messages over SSH."""

import shlex
import subprocess
from contextlib import contextmanager


class CaptureError(RuntimeError):
    """The live capture pipeline failed or terminated."""


def build_ssh_command(
    gateway,
    interface,
    mac,
    port=8080,
    user="root",
):
    """Construct the SSH and remote tcpdump command."""

    capture_filter = f"ether host {mac} and tcp port {port}"

    remote_command = shlex.join([
        "tcpdump",
        "-ni", interface,
        "-s", "0",
        "-U",
        "-w", "-",
        capture_filter,
    ])

    return [
        "ssh",
        "-T",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10",
        "-o", "ServerAliveInterval=15",
        "-o", "ServerAliveCountMax=3",
        f"{user}@{gateway}",
        remote_command,
    ]


def build_tshark_command(port=8080):
    """Construct the streaming tshark extraction command."""

    return [
        "tshark",
        "-l",
        "-n",
        "-r", "-",
        "-d", f"tcp.port=={port},http",
        "-Y",
        'http.request.method == "POST" && '
        'http.request.uri == "/inform"',
        "-T", "fields",
        "-e", "frame.number",
        "-e", "frame.time_epoch",
        "-e", "tcp.stream",
        "-e", "http.file_data",
    ]


def stop_process(process, timeout=5):
    """Terminate a subprocess, escalating to kill if needed."""

    if process is None:
        return

    if process.poll() is not None:
        return

    process.terminate()

    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


@contextmanager
def live_capture(
    gateway,
    interface,
    mac,
    port=8080,
    user="root",
):
    """Yield an iterator over live tshark capture lines.

    Both subprocesses are cleaned up when the context exits.
    Unexpected end-of-stream raises CaptureError.
    """

    ssh_process = None
    tshark_process = None

    try:
        ssh_process = subprocess.Popen(
            build_ssh_command(
                gateway,
                interface,
                mac,
                port,
                user,
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            start_new_session=True,
        )

        tshark_process = subprocess.Popen(
            build_tshark_command(port),
            stdin=ssh_process.stdout,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            start_new_session=True,
        )

        # The parent must not retain its copy of the
        # pipe connecting SSH and tshark.
        ssh_process.stdout.close()

        def capture_lines():
            for line in tshark_process.stdout:
                if line.strip():
                    yield line

            tshark_status = tshark_process.poll()
            ssh_status = ssh_process.poll()

            raise CaptureError(
                "Capture stream ended unexpectedly: "
                f"ssh={ssh_status}, "
                f"tshark={tshark_status}"
            )

        yield capture_lines()

    finally:
        try:
            stop_process(ssh_process)
        finally:
            try:
                stop_process(tshark_process)
            finally:
                for process in (ssh_process, tshark_process):
                    if process is not None:
                        if process.stdout is not None:
                            process.stdout.close()
