# Security and trust boundaries

Use the harness in a disposable or trusted repository. It is not a sandbox for adversarial repositories, model outputs or external programs.

## Shell and file tools

Shell execution refuses to run when a supported OS sandbox is unavailable. Linux uses Bubblewrap with separate PID/network/IPC namespaces, read-only host filesystem except the project, read-only `.git`, and a masked home directory with limited toolchain directories remounted. macOS uses the original Seatbelt profile; native Windows does not have an equivalent built-in sandbox. Installation of Bubblewrap is not proof that the kernel allows it. Run the live sandbox tests on the actual deployment machine. The shell child receives a scrubbed environment. The permission rules are heuristics, not a complete shell parser; an allow decision is not proof that a command has no effects. Project file tools use resolved-path checks; filesystem races and trusted skill content remain limitations.

## User intervention

Ctrl+C stops local execution where Python permits and unwinds the turn. Typed instructions are cooperative POSIX-terminal checkpoints, not asynchronous cancellation of a remote request. An interrupted tool may have partially changed local files or made external changes. Inspect the diff and verify before continuing. No rollback is promised. Exact approval is required at prompts; any other nonempty instruction cancels or redirects the active task.

## Local HTTP and preview

The shell retains network isolation. `localhost_get` is a separate, explicitly approved GET-only path for literal loopback addresses; it does not follow redirects or use proxies. GET endpoints can still have side effects; approve only expected local service requests. It returns at most 8 KiB of body, with a socket timeout, not a guarantee against a continuously dripping response. The static preview is user-launched, bound to IPv4 loopback, rejects directory listing and resolves paths against the chosen directory. Use a trusted output folder only, not an entire private repository. Start dynamic applications yourself after reviewing their source. The preview serves application code for manual use and is not OS-isolated.

The dashboard is read-only, binds to `127.0.0.1`, validates Host for its routes, avoids unsafe dynamic HTML, rejects unknown run IDs and symlinked run/result entries, and emits a restrictive content-security policy. It has no authentication, no public exposure option, and is not a multitenant service. Local users/programs may access its data. Keep it on loopback, avoid forwarding the port, and do not share raw logs.

## MCP

MCP is disabled unless the user supplies `--mcp-config`. Configuration is trusted executable configuration: each stdio command runs with the user's privileges, outside the shell sandbox. Environment values explicitly supplied in the config are passed to the server in addition to a scrubbed environment. Use narrow credentials, separate services and reviewed server packages. Do not commit config files with secrets. Namespaced discovered tools must fit the provider's tool-name constraints and have object input schemas; the local validator checks basic required fields/types, not all JSON Schema semantics. The server must enforce its own argument and authorization rules. Calls pass through human approval and are unavailable to exploration subagents. Server outputs are untrusted model context. A server timeout/interruption closes the connection; restart the CLI to reconnect. A timeout cannot reverse an already-completed external operation. Only stdio is implemented; no automatic service installation or remote authentication. Server stderr is not retained by default to avoid silently collecting external secrets; investigate a failing server using its own diagnostic command/logs.

## Telemetry privacy and coverage

Session and runtime logs may contain prompts, source diffs, command details, endpoint responses and tool output. Environment scrubbing does not automatically redact all such content. Use private filesystem permissions and review logs before publishing. Verification freshness is a bounded snapshot of text files (up to 1,000 files, up to 128 KiB each, excluding symlinks, certain cache directories and `.env*`); binaries and files outside coverage are invisible. Benchmark isolation copies a whitelist for supported fixtures, but it is not a formal security proof. The dashboard does not execute model actions.
