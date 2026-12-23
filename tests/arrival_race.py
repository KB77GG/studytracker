"""Two requests at once, with fixed meeting points whatever the platform makes of its threads."""

import threading
from unittest.mock import patch


class Race:
    """``gate``: (module, name) of the function with which a request asks for the writer slot.

    With another function the first request is held there, long before it asks for the slot.
    """

    gate = None

    def race(self, first, second, overtaken=True, between=None):
        """Both replies. The first request arrives, ``between`` happens, the second one arrives.

        Then both want the writer slot. ``overtaken``: it is offered to the second one first.
        """
        module, name = self.gate
        go_on, replies, self.done = getattr(module, name), {}, []
        calls = {"first": first, "second": second}
        held = {who: threading.Event() for who in calls}
        free = {who: threading.Event() for who in calls}
        if overtaken:
            free["second"].set()

        def offered(*args):
            who = threading.current_thread().name
            if who in held:
                held[who].set()
                free[who].wait(20)
            return go_on(*args)

        def run(who):
            try:
                replies[who] = calls[who]()
            finally:
                self.done.append(who)
                for event in (*free.values(), held[who]):
                    event.set()

        threads = {who: threading.Thread(name=who, target=run, args=(who,)) for who in calls}
        with patch.object(module, name, offered):
            threads["first"].start()
            self.assertTrue(held["first"].wait(10))
            if between:
                between()
            threads["second"].start()
            # Through by now or at the slot, unless it waits for its turn.
            (threads["second"].join if overtaken else held["second"].wait)(0.3)
            free["first"].set()
            for thread in threads.values():
                thread.join(30)
        return replies["first"], replies["second"]
