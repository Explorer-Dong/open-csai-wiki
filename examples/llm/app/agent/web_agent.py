# web_agent.py
import json
import os
import re
import shutil
import urllib.request

try:
    import readline
except ImportError:
    readline = None

RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[2m"
BLUE, CYAN, GREEN, RED = "\033[34m", "\033[36m", "\033[32m", "\033[31m"
PROMPT = f"\001{BOLD}{BLUE}\002❯\001{RESET}\002 " if readline else f"{BOLD}{BLUE}❯{RESET} "


def separator() -> str:
    return f"{DIM}{'─' * min(shutil.get_terminal_size().columns, 80)}{RESET}"


def call_model(system_prompt: str, messages: list[dict]) -> dict:
    request = urllib.request.Request(
        url="https://api.deepseek.com/anthropic/v1/messages",
        headers={
            "x-api-key": os.environ["DS_API_KEY"],
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        data=json.dumps(
            {
                "model": "deepseek-flash",
                "max_tokens": 8192,
                "system": system_prompt,
                "messages": messages,
                "tools": register_tools(),
            }
        ).encode(),
    )
    response = urllib.request.urlopen(request)
    return json.loads(response.read())


def register_tools() -> list[dict]:
    return [
        {
            "name": "web_search",
            "description": "Search the internet with keywords",
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "the key words of your query",
                    },
                },
                "required": ["query"],
            },
        },
        {
            "name": "web_fetch",
            "description": "Fetch the web page of the given URL",
            "input_schema": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "the URL of whe web page",
                    },
                },
                "required": ["url"],
            },
        },
    ]


def execute_tools(tool_name: str, tool_args: dict) -> str:

    def web_search(args: dict) -> str:
        try:
            request = urllib.request.Request(
                url="https://api.deepseek.com/v1/tools/search",
                data=json.dumps(
                    {
                        "query": args["query"],
                        "count": 3,
                    }
                ).encode(),
                headers={
                    "Authorization": f"Bearer {os.environ['DS_API_KEY']}",
                    "Content-Type": "application/json",
                },
            )
            response = urllib.request.urlopen(request)
            observation = response.read().decode()
        except Exception as e:
            observation = str(e)
        return observation

    def web_fetch(args: dict) -> str:
        try:
            request = urllib.request.Request(
                url="https://api.deepseek.com/v1/tools/fetch",
                data=json.dumps(
                    {
                        "url": args["url"],
                    }
                ).encode(),
                headers={
                    "Authorization": f"Bearer {os.environ['DS_API_KEY']}",
                    "Content-Type": "application/json",
                },
            )
            response = urllib.request.urlopen(request)
            observation = response.read().decode()
        except Exception as e:
            observation = str(e)
        return observation

    def calculator(args: dict) -> str:
        try:
            observation = str(eval(args["expression"]))
        except Exception as e:
            observation = str(e)
        return observation

    call_fn = {
        "web_search": web_search,
        "web_fetch": web_fetch,
        "calculator": calculator,
    }

    return call_fn[tool_name](tool_args)


def main():
    print(f"{BOLD}Web Agent{RESET} | {DIM}DeepSeek API{RESET}")
    while True:
        system_prompt = "边说边做，谨慎地联网求证，简洁地用中文回答，不要表格"
        messages = []
        try:
            print(separator())
            user_prompt = input(PROMPT).strip()
            print(separator())
            if not user_prompt:
                continue
            if user_prompt in ["/q", "stop"]:
                break
            messages.append({"role": "user", "content": user_prompt})

            while True:
                # 模型推理
                response = call_model(system_prompt, messages)
                contents = response["content"]
                messages.append({"role": "assistant", "content": contents})

                # 工具执行
                tool_results = []
                for content in contents:
                    if content["type"] == "text":
                        reply = re.sub(r"\*\*(.+?)\*\*", f"{BOLD}\\1{RESET}", content["text"])
                        print(f"\n{CYAN}●{RESET} {reply}")
                    elif content["type"] == "tool_use":
                        tool_id = content["id"]
                        tool_name = content["name"]
                        tool_args = content["input"]
                        arg_preview = str(next(iter(tool_args.values()), ""))[:50]
                        print(f"\n{GREEN}● {tool_name}{RESET}({DIM}{arg_preview}{RESET})")
                        observation = execute_tools(tool_name, tool_args)
                        lines = observation.splitlines() or [""]
                        preview = lines[0][:60]
                        if len(lines) > 1:
                            preview += f" ... +{len(lines) - 1} lines"
                        elif len(lines[0]) > 60:
                            preview += "..."
                        print(f"  {DIM}⎿  {preview}{RESET}")
                        tool_results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": tool_id,
                                "content": [{"type": "text", "text": observation}],
                            }
                        )
                messages.append({"role": "user", "content": tool_results})

                # 循环终止
                if response["stop_reason"] in ["end_turn", "max_tokens"]:
                    break

            print()
        except (KeyboardInterrupt, EOFError):
            break
        except Exception as err:
            print(f"\n{RED}● {type(err).__name__}: {err}{RESET}\n")


if __name__ == "__main__":
    main()
