#!/usr/bin/env python3
"""Minimal fake ACP stdio agent for testing AgyBackend without invoking real agy."""

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial-mode", default="default")
    parser.add_argument("--omit-modes", action="store_true")
    parser.add_argument("--fail-set-mode", action="store_true")
    parser.add_argument("--advertise-model", action="store_true")
    parser.add_argument("--fail-set-model", action="store_true")
    parser.add_argument("--startup-pause-file", default=None)
    parser.add_argument("--startup-pid-file", default=None)
    args, _ = parser.parse_known_args(argv)

    write_lock = threading.Lock()
    state_lock = threading.Lock()
    incoming: queue.Queue[dict[str, Any] | None] = queue.Queue()
    pending_events: dict[str, threading.Event] = {}
    pending_results: dict[str, dict[str, Any]] = {}

    session_id = f"fake-sess-{os.getpid()}"
    session_cwd = os.getcwd()
    current_mode = args.initial_mode
    mode_changes: list[str] = []
    session_state: dict[str, Any] = {"turns": 0, "word": None}
    cancel_event = threading.Event()
    cancel_file_ref: list[str | None] = [None]
    perm_seq = 0

    def send_msg(payload: dict[str, Any]) -> None:
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        with write_lock:
            sys.stdout.write(line)
            sys.stdout.flush()

    def send_result(req_id: Any, result: dict[str, Any]) -> None:
        send_msg({"jsonrpc": "2.0", "id": req_id, "result": result})

    def send_update(update: dict[str, Any]) -> None:
        send_msg(
            {
                "jsonrpc": "2.0",
                "method": "session/update",
                "params": {"sessionId": session_id, "update": update},
            }
        )

    def send_text(text: str) -> None:
        send_update(
            {
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": text},
            }
        )

    def request_permission(tool_call: dict[str, Any], options: list[dict[str, Any]] | None) -> dict[str, Any]:
        nonlocal perm_seq
        perm_seq += 1
        req_id = f"perm_{perm_seq}"
        evt = threading.Event()
        with state_lock:
            pending_events[req_id] = evt
        opts = options or [
            {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
            {"optionId": "deny", "name": "Deny", "kind": "reject_once"},
        ]
        send_msg(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": "session/request_permission",
                "params": {
                    "sessionId": session_id,
                    "toolCall": tool_call,
                    "options": opts,
                },
            }
        )
        if not evt.wait(timeout=10.0):
            raise RuntimeError("timed out waiting for permission response")
        with state_lock:
            pending_events.pop(req_id, None)
            return pending_results.pop(req_id, {})

    def reader_loop() -> None:
        while True:
            raw = sys.stdin.readline()
            if not raw:
                incoming.put(None)
                return
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            method = msg.get("method")
            if method is None and "id" in msg:
                resp_id = str(msg["id"])
                with state_lock:
                    pending_results[resp_id] = msg
                    evt = pending_events.get(resp_id)
                if evt is not None:
                    evt.set()
                continue
            if method == "session/cancel":
                cancel_event.set()
                cf = cancel_file_ref[0]
                if cf:
                    Path(cf).write_text("cancel_received\n", encoding="utf-8")
                continue
            incoming.put(msg)

    reader = threading.Thread(target=reader_loop, daemon=True)
    reader.start()

    while True:
        msg = incoming.get()
        if msg is None:
            return 0
        method = msg.get("method")
        req_id = msg.get("id")
        raw_params = msg.get("params")
        params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

        if method == "initialize":
            proto = params.get("protocolVersion", 1)
            send_result(
                req_id,
                {
                    "protocolVersion": proto,
                    "agentCapabilities": {},
                    "agentInfo": {"name": "fake-agy", "version": "0.1.0"},
                },
            )
            continue

        if method == "session/new":
            session_cwd = str(params.get("cwd") or session_cwd)
            if args.startup_pid_file or args.startup_pause_file:
                child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
                if args.startup_pid_file:
                    Path(args.startup_pid_file).write_text(
                        json.dumps({"pid": os.getpid(), "child_pid": child.pid}),
                        encoding="utf-8",
                    )
                if args.startup_pause_file:
                    deadline = time.monotonic() + 15.0
                    while not Path(args.startup_pause_file).exists() and time.monotonic() < deadline:
                        time.sleep(0.02)
            resp_payload: dict[str, Any] = {"sessionId": session_id}
            if not args.omit_modes:
                resp_payload["modes"] = {
                    "currentModeId": current_mode,
                    "availableModes": [
                        {"id": "default", "name": "Default"},
                        {"id": "auto", "name": "Auto"},
                    ],
                }
            if args.advertise_model:
                resp_payload["configOptions"] = [
                    {
                        "id": "model",
                        "name": "Model",
                        "category": "model",
                        "type": "select",
                        "currentValue": "default",
                        "options": [
                            {"value": "default", "name": "Default"},
                            {"value": "claude-opus-4", "name": "Opus"},
                        ],
                    }
                ]
            send_result(req_id, resp_payload)
            continue

        if method == "session/set_mode":
            if args.fail_set_mode:
                send_msg(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": "set_mode failed"},
                    }
                )
                continue
            new_mode = str(params.get("modeId") or current_mode)
            current_mode = new_mode
            mode_changes.append(new_mode)
            send_result(req_id, {})
            continue

        if method == "session/set_config_option":
            if args.fail_set_model:
                send_msg(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": "set_config_option failed"},
                    }
                )
                continue
            send_result(req_id, {"configOptions": []})
            continue

        if method == "session/prompt":
            session_state["turns"] += 1
            turn = session_state["turns"]
            prompt_blocks = params.get("prompt") or []
            full_prompt = "\n".join(
                block.get("text", "")
                for block in prompt_blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
            first_line = full_prompt.splitlines()[0] if full_prompt else ""
            try:
                parsed_dir = json.loads(first_line)
            except ValueError:
                parsed_dir = {"action": "echo"}
            directive: dict[str, Any] = parsed_dir if isinstance(parsed_dir, dict) else {"action": "echo"}

            if turn > 1 and session_state.get("word") is not None and directive.get("action") == "echo":
                payload = {
                    "turn": turn,
                    "recalled": session_state["word"],
                    "steer_prompt": full_prompt,
                    "session_id": session_id,
                    "pid": os.getpid(),
                }
                send_text("\n" + json.dumps(payload))
                send_result(
                    req_id,
                    {
                        "stopReason": "end_turn",
                        "usage": {"inputTokens": 8, "outputTokens": 4, "totalTokens": 12},
                    },
                )
                continue

            action = directive.get("action", "echo")

            if action == "inspect":
                payload = {
                    "prompt": full_prompt,
                    "argv": sys.argv,
                    "env_keys": sorted(os.environ.keys()),
                    "forced_env": {
                        k: os.environ.get(k)
                        for k in (
                            "ZDOTDIR",
                            "GIT_CONFIG_NOSYSTEM",
                            "GIT_CONFIG_GLOBAL",
                            "GIT_PAGER",
                            "GIT_TERMINAL_PROMPT",
                        )
                    },
                    "session_cwd": session_cwd,
                    "os_cwd": os.getcwd(),
                    "mode": current_mode,
                    "mode_changes": mode_changes,
                    "session_id": session_id,
                    "pid": os.getpid(),
                }
                send_text(json.dumps(payload))
                send_result(
                    req_id,
                    {
                        "stopReason": "end_turn",
                        "usage": {"inputTokens": 12, "outputTokens": 7, "totalTokens": 19},
                    },
                )
                continue

            if action == "permission":
                raw_tc = directive.get("toolCall")
                tool_call: dict[str, Any] = raw_tc if isinstance(raw_tc, dict) else {}
                raw_opts = directive.get("options")
                options: list[dict[str, Any]] | None = raw_opts if isinstance(raw_opts, list) else None
                resp = request_permission(tool_call, options)
                outcome = (resp.get("result") or {}).get("outcome")
                send_text(json.dumps({"outcome": outcome}))
                send_result(
                    req_id,
                    {
                        "stopReason": "end_turn",
                        "usage": {"inputTokens": 5, "outputTokens": 3, "totalTokens": 8},
                    },
                )
                continue

            if action == "long_output":
                total_chars = int(directive.get("chars", 2400))
                in_tok = int(directive.get("input_tokens", 123))
                out_tok = int(directive.get("output_tokens", 456))
                chunk_size = 500
                remaining = total_chars
                while remaining > 0:
                    take = min(chunk_size, remaining)
                    send_text("A" * take)
                    remaining -= take
                send_result(
                    req_id,
                    {
                        "stopReason": "end_turn",
                        "usage": {
                            "inputTokens": in_tok,
                            "outputTokens": out_tok,
                            "totalTokens": in_tok + out_tok,
                        },
                    },
                )
                continue

            if action == "steer_turn1":
                session_state["word"] = directive.get("word", "mango")
                ready_file = directive.get("ready_file")
                gate_file = directive.get("gate_file")
                if ready_file:
                    Path(ready_file).write_text(
                        json.dumps({"pid": os.getpid(), "session_id": session_id}),
                        encoding="utf-8",
                    )
                if gate_file:
                    deadline = time.monotonic() + 10.0
                    while not Path(gate_file).exists() and time.monotonic() < deadline:
                        if cancel_event.is_set():
                            break
                        time.sleep(0.02)
                send_text(f"turn1:{session_state['word']}")
                send_result(
                    req_id,
                    {
                        "stopReason": "cancelled" if cancel_event.is_set() else "end_turn",
                        "usage": {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15},
                    },
                )
                continue

            if action == "hang":
                ready_file = directive.get("ready_file")
                child_pid_file = directive.get("child_pid_file")
                cancel_file_ref[0] = directive.get("cancel_file")
                if child_pid_file:
                    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
                    Path(child_pid_file).write_text(str(child.pid), encoding="utf-8")
                if ready_file:
                    Path(ready_file).write_text(str(os.getpid()), encoding="utf-8")
                while True:
                    time.sleep(0.05)

            send_text(full_prompt)
            send_result(
                req_id,
                {
                    "stopReason": "end_turn",
                    "usage": {"inputTokens": 3, "outputTokens": 2, "totalTokens": 5},
                },
            )
            continue

        if req_id is not None:
            send_msg(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            )


if __name__ == "__main__":
    raise SystemExit(main())
