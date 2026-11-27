"""python -m birdsync [--simulate]"""
import argparse
import signal
import sys
import threading

from . import config
from .service import Service
from .web import make_server


def main():
    ap = argparse.ArgumentParser(prog="birdsync", description="BirdSync Raspberry Pi service")
    ap.add_argument("--config", help="path to config.toml")
    ap.add_argument("--simulate", action="store_true", help="run on any computer, no hardware")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--set-password", action="store_true", help="choose the web password")
    args = ap.parse_args()
    settings = config.load(args.config, simulate=args.simulate or None, host=args.host,
                           port=args.port)
    if args.set_password:
        import getpass
        password = getpass.getpass("New web password: ")
        if len(password) < 8:
            sys.exit("Use at least 8 characters.")
        path = settings.data_dir / "password.hash"
        path.touch(mode=0o600)
        path.write_text(config.hash_password(password) + "\n")
        print("Saved.")
        return
    if settings.simulate and not args.host:
        settings.host = "127.0.0.1"
    service = Service(settings)
    server = make_server(service)
    service.start()
    signal.signal(signal.SIGTERM,
                  lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
    print(f"BirdSync panel on http://{settings.host}:{server.server_port}"
          + (" (simulation)" if settings.simulate else ""))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        server.server_close()


if __name__ == "__main__":
    main()
