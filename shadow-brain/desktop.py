"""How the desktop app runs the brain. The app holds this process's stdin open; when it closes, whether the app quit
or crashed, the brain shuts down the normal way and never runs on without a window."""
import sys
import threading

import uvicorn

import auth


def stop_with_the_app(server: uvicorn.Server) -> None:
    sys.stdin.buffer.read()
    server.should_exit = True


def main() -> None:
    server = uvicorn.Server(uvicorn.Config("server:app", host="127.0.0.1", port=int(auth.PORT), access_log=False,
                                           timeout_graceful_shutdown=3))
    threading.Thread(target=stop_with_the_app, args=(server,), daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
