import threading


def test_a_turn_collected_while_its_thread_holds_the_lock_does_not_freeze(client):
    import server

    claim = server._claim("c1")

    def collected_mid_lock():
        with server._sessions_lock:
            server._forget_turn("c1", claim, threading.Event())

    thread = threading.Thread(target=collected_mid_lock, daemon=True)
    thread.start()
    thread.join(5)
    assert not thread.is_alive()
    assert "c1" not in server._busy
