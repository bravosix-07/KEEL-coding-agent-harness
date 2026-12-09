"""Human turn control: one terminal reader, cooperative checkpoints, hard interrupt."""
import select
import sys

class TurnInterrupted(KeyboardInterrupt):
    def __init__(self, instruction=''):
        self.instruction = instruction
        super().__init__(instruction)


STOP_WORDS = {"/stop", "/cancel", "stop", "cancel", "abort", "stop this task", "cancel this task", "leave it for now", "leave this for now"}

def intervention(line):
    """Treat common explicit stop phrases as cancellation, other text as a new task."""
    return "" if line.strip().casefold().rstrip(".! ") in STOP_WORDS else line.strip()


def checkpoint():
    """Read a completed terminal line if available, never block noninteractive runs.

    Ctrl+C is handled separately by Python even during a blocking call. A line
    redirects by ending the current turn, not by granting a pending permission.
    """
    if not sys.stdin.isatty():
        return
    try:
        ready, _, _ = select.select([sys.stdin], [], [], 0)
    except (OSError, ValueError, TypeError):
        return
    if ready:
        line = sys.stdin.readline().strip()
        if line:
            raise TurnInterrupted(intervention(line))
