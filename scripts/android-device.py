"""Run Desk Dashboard's ADB commands against one selected device."""

from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import NamedTemporaryFile


DEFAULT_FILE = Path(__file__).resolve().parents[1] / ".adb-device"


def connect_app(adb: list[str], package: str, config_path: str) -> int:
    from deskdash.config import ConfigError, load_config
    from setup_address import local_ipv4

    try:
        config = load_config(config_path)
    except (ConfigError, ValueError) as error:
        print(f"Could not load the agent config: {error}", file=sys.stderr)
        return 1
    host = local_ipv4() if config.host in ("0.0.0.0", "::") else config.host
    if not host or not 1 <= config.port <= 65535:
        print("Could not determine a valid agent address.", file=sys.stderr)
        return 1
    if host in ("localhost", "127.0.0.1", "::1"):
        subprocess.run([*adb, "reverse", f"tcp:{config.port}", f"tcp:{config.port}"], check=True)
        host = "127.0.0.1"
    command = shlex.join([
        "am", "start", "-W", "-n", f"{package}/.ConnectActivity",
        "--es", "host", host, "--ei", "port", str(config.port),
        "--es", "token", config.token,
    ])
    # Pass the credential over stdin so it never appears in the local process arguments.
    result = subprocess.run(
        [*adb, "shell", "-T", "sh"],
        input=command.encode("utf-8") + b"\n",
        capture_output=True,
    )
    if result.returncode or b"Status: ok" not in result.stdout:
        print("Could not open connection setup. Check ADB and install the current APK.", file=sys.stderr)
        return 1
    print(f"Opened Desk Dashboard for {host}:{config.port}.")
    return 0


def connected_devices() -> dict[str, str]:
    output = subprocess.check_output(["adb", "devices", "-l"], text=True)
    devices = {}
    for line in output.splitlines():
        fields = line.split(maxsplit=2)
        if len(fields) >= 2 and not line.startswith("List of devices attached"):
            serial, state = fields[:2]
            details = fields[2] if len(fields) == 3 else ""
            devices[serial] = details if state == "device" else f"{state} {details}".rstrip()
    return devices


def choose_device(devices: dict[str, str]) -> str:
    serials = list(devices)
    for number, (serial, details) in enumerate(devices.items(), start=1):
        print(f"  {number}. {serial}  {details}".rstrip(), file=sys.stderr)

    while True:
        print("Choose the default Android device (Enter to cancel): ", end="", file=sys.stderr, flush=True)
        try:
            choice = input().strip()
        except EOFError:
            raise SystemExit("Device selection needs input. Run just device-default.") from None
        if not choice:
            raise SystemExit("Device selection cancelled.")
        try:
            number = int(choice)
        except ValueError:
            continue
        if 1 <= number <= len(serials):
            return serials[number - 1]


def select_serial(*, choose: bool) -> str:
    if not choose:
        try:
            saved = DEFAULT_FILE.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            saved = ""
        if saved:
            return saved
    devices = connected_devices()
    if not devices:
        raise SystemExit("No Android devices found. Connect a device and enable ADB.")
    if len(devices) == 1 and not choose:
        return next(iter(devices))

    serial = choose_device(devices)
    # Replace atomically so another command never reads a partially saved serial.
    with NamedTemporaryFile(dir=DEFAULT_FILE.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        temporary.write(f"{serial}\n".encode())
    try:
        temporary_path.replace(DEFAULT_FILE)
    finally:
        temporary_path.unlink(missing_ok=True)
    print(f"Saved {serial} as the default Android device.", file=sys.stderr)
    return serial


def main(args: list[str]) -> int:
    operation, *arguments = args
    try:
        serial = select_serial(choose=operation == "choose")
        if operation == "choose":
            return 0
        adb = ["adb", "-s", serial]
        if operation == "connect":
            return connect_app(adb, *arguments)
        if operation == "install-and-launch":
            apk, package = arguments
            subprocess.run([*adb, "install", "-r", apk], check=True)
            arguments = ["shell", "am", "start", "-n", f"{package}/.MainActivity"]
        elif operation == "app-logcat":
            package, = arguments
            pid = subprocess.check_output(
                [*adb, "shell", "pidof", "-s", package], text=True
            ).strip()
            arguments = ["logcat", f"--pid={pid}"]
        else:
            arguments = args
        subprocess.run([*adb, *arguments], check=True)
    except subprocess.CalledProcessError as error:
        if DEFAULT_FILE.is_file():
            print("To change the saved Android device, run just device-default.", file=sys.stderr)
        return error.returncode
    except OSError as error:
        print(f"Could not run the Android device command: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Pass an ADB command or use just device-default.")
    sys.exit(main(sys.argv[1:]))
