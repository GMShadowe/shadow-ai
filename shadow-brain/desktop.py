"""How the desktop app runs the brain. The app holds this process's stdin open; when it closes, whether the app quit
or crashed, the brain shuts down the normal way and never runs on without a window."""
import faulthandler
import os
import sys
import threading

import uvicorn

import auth

# The app kills the brain 8 seconds after asking it to stop, so everything here has to fit in that.
MEMORY_SECONDS = 3.5
TURN_SECONDS = 1


def stop_with_the_app(server: uvicorn.Server) -> None:
    sys.stdin.buffer.read()
    if not server.started:
        os._exit(0)  # still loading: nothing has been asked of it, so there is nothing to save
    sys.modules["server"].stop_turns()
    server.should_exit = True


def finish() -> None:
    """Saves what is still waiting and gives the model's memory back."""
    import providers
    from memory import saver
    try:
        saver.settle(MEMORY_SECONDS)
    except TimeoutError:
        print("[memory] still saving when Shadow closed, so the last messages may not be remembered")
    providers.let_go()
    if not sys.modules["server"].turns_ended(TURN_SECONDS):
        print("[chat] a reply was still running when Shadow closed")


def main() -> None:
    # A crash inside a library leaves no Python error; this puts where it happened in the log.
    faulthandler.enable()
    server = uvicorn.Server(uvicorn.Config("server:app", host="127.0.0.1", port=int(auth.PORT), access_log=False,
                                           timeout_graceful_shutdown=2))
    threading.Thread(target=stop_with_the_app, args=(server,), daemon=True).start()
    server.run()
    if not server.started:
        sys.exit(1)
    finish()
    sys.stdout.flush()
    # Not a plain return: Python would wait for every background thread, a summary being written among them.
    os._exit(0)


if __name__ == "__main__":
    main()
