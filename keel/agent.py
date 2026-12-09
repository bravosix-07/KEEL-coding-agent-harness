import argparse

from . import commands
from . import compact
from . import history
from . import session
from .llm import SYSTEM_PROMPT
from . import sandbox
from .ui import ui


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true", help="continue the last session")
    parser.add_argument("--debug", action="store_true", help="show the raw model response")
    parser.add_argument("--mcp-config", help="explicit trusted MCP configuration file")
    cli = parser.parse_args()
    from .mcp import MCPManager
    with MCPManager(cli.mcp_config):
        run_cli(cli)


def run_cli(cli):

    ui.banner(sandbox.name())

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if cli.resume:
        saved = session.all_sessions()
        if saved:
            messages = session.open_session(saved[0]["id"])
            from .observations import repair_pairing
            if messages and messages[0].get("role") == "system":
                messages[0]["content"] = SYSTEM_PROMPT
                session.compacted(messages)
            if repair_pairing(messages): session.save(messages)
            history.strip(messages)
            ui.resumed(messages)
            ui.replay(messages)

    pending = ""
    while True:
        user_input = pending or ui.ask()
        pending = ""
        if not user_input:
            break

        if user_input.startswith("/"):
            messages = commands.handle(user_input, messages)
            session.save(messages)
            continue

        from .turn import run_turn
        usage, task = run_turn(messages, user_input, cli.debug, interactive=True)
        pending = task.next_instruction
        ui.note(f"Task {task.state} ({task.outcome}): {task.path}")
        if task.outcome != "interrupted" and usage and compact.needed(usage):
            try:
                messages = commands.compact(messages)
            except KeyboardInterrupt:
                ui.note("Compaction interrupted; conversation retained.")

    ui.summary()


if __name__ == "__main__":
    main()
