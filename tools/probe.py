"""Read-only check of a Xiaomi Humidifier P3 with the integration's own miIO client.

Usage:  python tools/probe.py [IP address]

It asks for the token (the input is hidden and never printed), then sends two read-only
requests: ``miIO.info`` and ``get_properties``. Nothing on the humidifier is changed.
Needs Python 3.12+ and the ``cryptography`` package; Home Assistant is not needed.
"""

from __future__ import annotations

import asyncio
from dataclasses import fields
import getpass
import importlib
from pathlib import Path
import sys
import types

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "xiaomi_humidifier_p3"


def _load() -> tuple[types.ModuleType, types.ModuleType]:
    """Import miio.py and device.py without the package's __init__ (it needs Home Assistant)."""
    package = types.ModuleType("p3_probe")
    package.__path__ = [str(PACKAGE_DIR)]
    sys.modules["p3_probe"] = package
    try:
        return importlib.import_module("p3_probe.miio"), importlib.import_module("p3_probe.device")
    except ModuleNotFoundError as err:
        if err.name and err.name.startswith("cryptography"):
            sys.exit("The 'cryptography' package is missing. Install it:  python -m pip install cryptography")
        raise


async def _probe(host: str, token: str) -> int:
    miio, device_module = _load()
    try:
        client = miio.MiioClient(host, token)
    except ValueError:
        print("FAILED: the token must be exactly 32 hexadecimal characters (0-9, a-f).")
        return 2

    device = device_module.P3Device(client)
    try:
        info = await device.async_info()
        print("miIO.info: OK")
        print(f"  model     {info.model}")
        print(f"  firmware  {info.firmware}")
        print(f"  hardware  {info.hardware}")
        print(f"  mac       {info.mac}")
        if info.model != device_module.MODEL:
            print(f"NOTE: the integration supports only {device_module.MODEL}.")

        state = await device.async_get_state()
        print("get_properties: OK")
        for field in fields(state):
            print(f"  {field.name:<18} {getattr(state, field.name)!r}")
        print(f"  {'water_low':<18} {state.water_low!r}")
    except miio.MiioHandshakeError as err:
        print(f"FAILED: no answer from {host} ({err}).")
        print("Check the IP address and that this computer is in the same network as the humidifier.")
        return 1
    except miio.MiioCommandTimeout as err:
        print(f"FAILED: the device answers the hello, but not the command ({err}).")
        print("This means the token is wrong.")
        return 1
    except miio.MiioError as err:
        print(f"FAILED: {type(err).__name__}: {err}")
        return 1
    finally:
        await device.async_close()

    print("RESULT: the local client works with this humidifier.")
    return 0


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else input("IP address of the humidifier: ").strip()
    token = getpass.getpass("Token (32 hex characters, the input is hidden): ").strip()
    if not host or not token:
        print("The IP address and the token are both required.")
        return 2
    print(f"Asking {host} ...")
    return asyncio.run(_probe(host, token))


if __name__ == "__main__":
    sys.exit(main())
