
"""Live capture of UniFi Inform messages over SSH."""

import os
import select
import shlex
import subprocess
from contextlib import ExitStack, closing, contextmanager


class CaptureError(RuntimeError):
    """The live capture pipeline failed or terminated."""


class TransportError(CaptureError):
    """An established local pipeline lost its capture stream."""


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

    failure = None
    try:
        process.terminate()
        process.wait(timeout=timeout)
        return
    except subprocess.TimeoutExpired:
        pass
    except OSError as exc:
        failure = exc

    kill_failed = False
    try:
        process.kill()
    except OSError as exc:
        # Even if signaling failed, the child may be exiting independently.
        failure = exc
        kill_failed = True
    try:
        process.wait(timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise CaptureError(
            f"Child PID {process.pid} could not be confirmed reaped"
            + (" after kill failed" if kill_failed else "")
        ) from exc
    if failure is not None:
        raise failure


def _interruptible_lines(stream, stop_requested):
    """Check for shutdown even when tshark is idle or midway through a line."""
    fd = stream.fileno()
    pending = bytearray()
    while not stop_requested():
        ready, _, _ = select.select([fd], [], [], 0.25)
        if not ready or stop_requested():
            continue
        chunk = os.read(fd, 65536)
        if not chunk:
            # Only a newline completes a frame, even for valid UTF-8.
            return
        parts = chunk.split(b"\n")
        pending.extend(parts[0])
        for part in parts[1:]:
            if stop_requested():
                return
            yield pending.decode("utf-8") + "\n"
            pending = bytearray(part)


@contextmanager
def live_capture(
    gateway,
    interface,
    mac,
    port=8080,
    user="root",
    stop_requested=None,
):
    """Yield an iterator over live tshark capture lines.

    Both subprocesses are cleaned up when the context exits.
    Unexpected EOF raises TransportError. Local startup and cleanup errors
    propagate to the caller and must not trigger reconnection.
    """

    with ExitStack() as cleanup:
        if stop_requested and stop_requested():
            yield iter(())
            return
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

        cleanup.callback(stop_process, ssh_process)
        # Close the parent's pipe end even if startup fails or is cancelled.
        with closing(ssh_process.stdout):
            if stop_requested and stop_requested():
                yield iter(())
                return
            tshark_process = subprocess.Popen(
                build_tshark_command(port),
                stdin=ssh_process.stdout,
                stdout=subprocess.PIPE,
                text=stop_requested is None,
                encoding="utf-8" if stop_requested is None else None,
                bufsize=1 if stop_requested is None else 0,
                start_new_session=True,
            )
            cleanup.callback(tshark_process.stdout.close)
            cleanup.callback(stop_process, tshark_process)

        def capture_lines():
            lines = tshark_process.stdout
            if stop_requested is not None:
                lines = _interruptible_lines(lines, stop_requested)
            for line in lines:
                if line.strip():
                    yield line

            if stop_requested and stop_requested():
                return

            tshark_status = tshark_process.poll()
            ssh_status = ssh_process.poll()

            raise TransportError(
                "Capture stream ended unexpectedly: "
                f"ssh={ssh_status}, "
                f"tshark={tshark_status}"
            )

        yield capture_lines()
