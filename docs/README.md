# EasyGameChat documentation

EasyGameChat is a small chat server and client library for games and applications. The server is written in Go. Python and C++ clients are included, and the C ABI can be used from other engines and languages.

The protocol is JSON over TLS, with one global chat room per server.

> These docs track the `main` branch. The project is pre-1.0.

## 5-minute quickstart

### 1. Start the server

```bash
go run . --dev
```

`--dev` does three things:

- binds to `127.0.0.1:3000`
- generates `certs/dev.crt` and `certs/dev.key` if needed
- disables authentication

Do not expose development mode to untrusted networks.

### 2. Connect from Python

```bash
pip install easygamechat
```

```python
import time
from easygamechat import EasyGameChat

client = EasyGameChat("127.0.0.1", 3000, verify_cert=False)
client.set_message_callback(lambda sender, text: print(f"[{sender}] {text}"))
if not client.connect("alice", ""):
    raise RuntimeError("Could not connect")
try:
    time.sleep(0.2)  # Allow for the initial 100 ms send interval in 0.4.0.
    if not client.send_message("hello"):
        raise RuntimeError("Message was not sent")
    input()  # Keep receiving messages until you press Enter.
finally:
    client.disconnect()
```

Leave Alice running in her terminal. The server only sends chat messages to other clients.

### 3. Connect from C++

In another terminal, build and install the library. Replace `/path/to/prefix` with an installation directory.

```bash
cmake -S clients/cpp -B build
cmake --build build
cmake --install build --prefix /path/to/prefix
```

In a separate directory for the example, save this as `CMakeLists.txt`.

```cmake
cmake_minimum_required(VERSION 3.15)
project(quickstart LANGUAGES CXX)
add_executable(your_target main.cpp)
find_package(easygamechat CONFIG REQUIRED)
target_link_libraries(your_target PRIVATE easygamechat::easygamechat)
```

Save this as `main.cpp` in the same directory.

```cpp
#include <easygamechat/easygamechat.hpp>
#include <chrono>
#include <iostream>
#include <thread>

int main() {
  egc::EasyGameChat client("127.0.0.1", 3000);
  client.setTLSVerification(false);  // Local development server only.
  client.setMessageCallback([](const std::string& sender, const std::string& text) {
    std::cout << "[" << sender << "] " << text << std::endl;
  });
  if (!client.connect("bob", "")) {
    return 1;
  }
  // Allow for the initial 100 ms send interval in 0.4.0.
  std::this_thread::sleep_for(std::chrono::milliseconds(200));
  if (!client.sendMessage("hello from C++")) {
    return 1;
  }
  std::cin.get();  // Press Enter to disconnect.
}
```

From that directory on Linux, use the same installation prefix as above.

```bash
cmake -S . -B consumer -DCMAKE_PREFIX_PATH=/path/to/prefix
cmake --build consumer
./consumer/your_target
```

Alice should print `[bob] hello from C++`. Press Enter in Alice's terminal to disconnect her, then run the [short Python example](https://github.com/FabioArdis/EasyGameChat/blob/main/README.md#python) while Bob is still connected. Bob should print `[alice] hello`. Press Enter in Bob's terminal to finish.

See the [C++ client guide](cpp.md) for the rest of the API.

## Production setup

Production mode requires TLS certificates and a JWT secret:

```bash
export EASYGAMECHAT_JWT_SECRET="$(openssl rand -hex 32)"
go run . --listen :3000 --cert /path/to/server.crt --key /path/to/server.key
```

Generate tokens for your users with the same secret:

```bash
go run . generate-token alice
```

See [Server](server.md) and [Security](security.md) for details.

## Guides

- [Server](server.md)
- [Python client](python.md)
- [C++ client](cpp.md)
- [Protocol](protocol.md)
- [Security](security.md)
