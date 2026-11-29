"""Print the agent host settings for the Android app."""

import socket


def local_ipv4(destination: str = "1.1.1.1") -> str | None:
    try:
        # UDP connect selects the outgoing interface without sending a packet.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
            connection.connect((destination, 9))
            return connection.getsockname()[0]
    except OSError:
        return None


def main() -> None:
    hostname = socket.gethostname()
    address = local_ipv4()

    if hostname:
        print(f"     Hostname: {hostname}")
    if address:
        print(f"     IPv4 address: {address}")
    if not hostname and not address:
        print("     Host: no network address detected")


if __name__ == "__main__":
    main()
