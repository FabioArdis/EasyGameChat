"""Exercise the two quickstarts with the checkout's server, wheel and installed C++ package (Linux)."""

import asyncio
import os
import re
import signal
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def blocks(page, language):
    return re.findall(r"^```" + language + r"\n(.*?)^```$", page, re.MULTILINE | re.DOTALL)


def quickstart(file, heading):
    text = (ROOT / file).read_text(encoding="utf-8")
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def build(tmp, docs, readme):
    # Match the documented shell commands before running fixed argument lists.
    prefix = tmp / "install"
    installation = [
        "cmake -S clients/cpp -B build",
        "cmake --build build",
        "cmake --install build --prefix /path/to/prefix",
    ]
    commands = ["go run . --dev\n", "pip install easygamechat\n", "\n".join(installation) + "\n"]
    consumer = [
        "cmake -S . -B consumer -DCMAKE_PREFIX_PATH=/path/to/prefix",
        "cmake --build consumer",
        "./consumer/your_target",
    ]
    if blocks(readme, "bash") != commands or blocks(docs, "bash") != commands + ["\n".join(consumer) + "\n"]:
        raise ValueError("quickstart shell commands changed, update the smoke test")
    package = quickstart("clients/python/README.md", "Quick start")
    if blocks(package, "python")[:1] != blocks(readme, "python") or blocks(package, "bash") != commands[:1]:
        raise ValueError("the Python package quickstart differs from the README")
    for page in ("clients/python/README.md", "docs/python.md"):
        if blocks(quickstart(page, "Install"), "bash")[:1] != commands[1:2]:
            raise ValueError(f"unexpected install command in {page}")
    cmake, = blocks(docs, "cmake")
    target, = blocks(readme, "cmake")
    cpp_guide = (ROOT / "docs/cpp.md").read_text(encoding="utf-8")
    if blocks(cpp_guide, "bash")[:1] != commands[2:] or blocks(cpp_guide, "cpp")[:1] != blocks(docs, "cpp"):
        raise ValueError("the C++ guide differs from the quickstart")
    if not cmake.endswith(target) or blocks(cpp_guide, "cmake") != [target]:
        raise ValueError("the guides disagree on the CMake consumer")

    def run(*args, **kwargs):
        subprocess.run(args, cwd=tmp, check=True, timeout=180, **kwargs)

    # Run pip install easygamechat in a fresh venv with only this checkout's wheel available.
    run(sys.executable, "-m", "venv", "venv")
    run(tmp / "venv/bin/pip", "wheel", "--no-deps", "-w", "wheels", ROOT / "clients/python")
    run(tmp / "venv/bin/pip", "install", "easygamechat",
        env={**os.environ, "PIP_NO_INDEX": "1", "PIP_FIND_LINKS": (tmp / "wheels").as_uri()})

    (tmp / "clients").symlink_to(ROOT / "clients", target_is_directory=True)
    cpp, = blocks(docs, "cpp")
    (tmp / "main.cpp").write_text(cpp, encoding="utf-8")
    (tmp / "CMakeLists.txt").write_text(cmake, encoding="utf-8")
    for command in installation + consumer[:-1]:
        run(*(arg.replace("/path/to/prefix", str(prefix)) for arg in command.split()))


@asynccontextmanager
async def launch(cwd, *args):
    process = await asyncio.create_subprocess_exec(
        *args, cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT, start_new_session=True,
    )
    try:
        yield process
    finally:
        # go run starts the server as a child. Stop the entire group, including on timeout.
        if process.returncode is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                await asyncio.wait_for(process.wait(), 5)
            except asyncio.TimeoutError:
                os.killpg(process.pid, signal.SIGKILL)
                await asyncio.wait_for(process.wait(), 5)
            except ProcessLookupError:
                await asyncio.wait_for(process.wait(), 5)


async def expect(process, expected, *, server=False):
    async def received():
        async for raw in process.stdout:
            line = raw.decode().strip()
            if (expected in line if server else line == expected):
                print(f"Received {expected}")
                return
        raise RuntimeError(f"process ended before {expected!r}")

    try:
        await asyncio.wait_for(received(), 90 if server else 12)
    except asyncio.TimeoutError:
        raise RuntimeError(f"timed out waiting for {expected!r}") from None


async def exchange(tmp, docs, readme):
    # Run the real development command outside the checkout, including its disposable certs/.
    server_dir = tmp / "server-root"
    server_dir.mkdir()
    for name in ("go.mod", "go.sum", "main.go", "server"):
        (server_dir / name).symlink_to(ROOT / name)
    to_alice, to_bob = re.findall(r"`(\[(?:bob|alice)\] [^`\n]+)`", docs)
    listen, = blocks(docs, "python")
    send, = blocks(readme, "python")
    (tmp / "listen.py").write_text(listen, encoding="utf-8")
    (tmp / "send.py").write_text(send, encoding="utf-8")
    python = tmp / "venv/bin/python"
    async with launch(server_dir, "go", "run", ".", "--dev") as server:
        await expect(server, "server listening", server=True)
        async with launch(tmp, python, "-u", "listen.py") as alice:
            await expect(alice, "[Server] alice joined the chatroom")
            async with launch(tmp, tmp / "consumer/your_target") as bob:
                await expect(alice, to_alice)
                alice.stdin.write(b"\n")
                await alice.stdin.drain()
                alice.stdin.close()
                if await asyncio.wait_for(alice.wait(), 12):
                    raise RuntimeError("Python listener failed")
                await expect(bob, "[Server] alice left the chatroom")
                async with launch(tmp, python, "-u", "send.py") as sender:
                    await expect(bob, to_bob)
                    if await asyncio.wait_for(sender.wait(), 12):
                        raise RuntimeError("README client failed")
                bob.stdin.close()
                if await asyncio.wait_for(bob.wait(), 12):
                    raise RuntimeError("C++ listener failed")


if __name__ == "__main__":
    guide = quickstart("docs/README.md", "5-minute quickstart")
    intro = quickstart("README.md", "Quick start")
    with tempfile.TemporaryDirectory() as folder:
        build(Path(folder), guide, intro)
        asyncio.run(exchange(Path(folder), guide, intro))
