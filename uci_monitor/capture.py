
"""Live capture of UniFi Inform messages over SSH."""

import os
import select
import shlex
import subprocess
import time
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass


# Bytes before LF, including tshark fields and the hex-encoded Inform.
MAX_CAPTURE_LINE_BYTES = 16 * 1024 * 1024


@dataclass
class FramingStats:
    oversized: int = 0
    invalid_utf8: int = 0


class CaptureError(RuntimeError):
    """The live capture pipeline failed or terminated."""


class TransportError(CaptureError):
    """An established local pipeline lost its capture stream."""


class WatchdogError(TransportError):
    """A session exceeded a monitored-time deadline."""

    reason = "Watchdog timeout"

    def __init__(self, elapsed):
        self.elapsed = elapsed
        super().__init__(f"{self.reason} after {elapsed:g}s of monitored time")


class CaptureInactivityError(WatchdogError):
    reason = "Capture inactivity"


class AcceptedRecordTimeout(WatchdogError):
    reason = "Accepted-record timeout"


class CaptureWatchdog:
    """Accumulate only monotonic time spent reading and framing capture output."""

    def __init__(self, idle_timeout, accepted_timeout):
        self.idle_timeout = idle_timeout
        self.accepted_timeout = accepted_timeout
        self.idle_ns = self.unaccepted_ns = 0
        self.resume()

    def resume(self):
        # Start a new monitored span without forgiving prior inactivity.
        self.last_ns = time.monotonic_ns()

    def check(self):
        """Charge the last span and bound the next select by both deadlines."""
        now = time.monotonic_ns()
        delta = now - self.last_ns
        self.last_ns = now
        self.idle_ns += delta
        self.unaccepted_ns += delta
        wait = 0.25
        for timeout, elapsed_ns, error in (
            (self.idle_timeout, self.idle_ns, CaptureInactivityError),
            (self.accepted_timeout, self.unaccepted_ns, AcceptedRecordTimeout),
        ):
            if timeout:
                elapsed = elapsed_ns / 1_000_000_000
                if elapsed >= timeout:
                    raise error(elapsed)
                wait = min(wait, timeout - elapsed)
        return wait

    def line_received(self):
        self.idle_ns = 0

    def accepted(self):
        self.unaccepted_ns = 0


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
        "--",  # End local SSH option parsing before the destination.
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


def _interruptible_lines(stream, stop_requested, watchdog=None, framing=None):
    """Check for shutdown even when tshark is idle or midway through a line."""
    fd = stream.fileno()
    pending = bytearray()
    discarding = False
    if framing is None:
        framing = FramingStats()
    if watchdog:
        watchdog.resume()
    while not stop_requested():
        wait = watchdog.check() if watchdog else 0.25
        ready, _, _ = select.select([fd], [], [], wait)
        if stop_requested():
            return
        if watchdog:
            watchdog.check()
        if not ready:
            continue
        chunk = os.read(fd, 65536)
        if not chunk:
            # Only a newline completes a frame, even for valid UTF-8.
            return
        parts = chunk.split(b"\n")
        for index, part in enumerate(parts):
            if stop_requested():
                return
            if watchdog:
                watchdog.check()
            if not discarding:
                if len(pending) + len(part) > MAX_CAPTURE_LINE_BYTES:
                    framing.oversized += 1
                    pending.clear()
                    discarding = True
                else:
                    pending.extend(part)
            if index == len(parts) - 1:
                # The last fragment has no LF. Retain only bounded state.
                continue
            if discarding:
                discarding = False
                continue
            try:
                line = pending.decode("utf-8")
            except UnicodeDecodeError:
                framing.invalid_utf8 += 1
                continue
            finally:
                pending.clear()
            if line.strip():
                if watchdog:
                    watchdog.line_received()
                yield line + "\n"
                # The caller has finished decoding, archiving and reporting.
                if watchdog:
                    watchdog.resume()


@contextmanager
def live_capture(
    gateway,
    interface,
    mac,
    port=8080,
    user="root",
    stop_requested=None,
    watchdog=None,
    framing=None,
):
    """Yield an iterator over live tshark capture lines.

    Both subprocesses are cleaned up when the context exits.
    Unexpected EOF raises TransportError. Local startup and cleanup errors
    propagate to the caller and must not trigger reconnection.
    """

    if (watchdog or framing is not None) and stop_requested is None:
        stop_requested = lambda: False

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
            if stop_requested is not None:
                yield from _interruptible_lines(
                    tshark_process.stdout, stop_requested, watchdog, framing
                )
            else:
                # Retain the original text iterator for callers without polling.
                for line in tshark_process.stdout:
                    if line.endswith("\n") and line.strip():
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
