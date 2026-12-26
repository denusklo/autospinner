# The pass-through: the app outside the home network

Proven with the tests, with recorded moves, and with a run over two real machines (work order 149). No phone has used it.

## What it is for

A network program on the PC can take all traffic, except the traffic to the addresses on a list. Cloudflare WARP does this in its exclude mode. The address of a phone outside the home cannot be on that list. Thus this PC cannot get a direct VPN connection to the phone. The VPN (Tailscale) then sends each picture through a relay. A relay is too slow for most Go calls.

A second machine at home without such a program can get a direct connection. `passthrough.py` operates on that machine:

```
phone == VPN, the internet ==> second machine: passthrough.py == VPN, the home network ==> PC: server.py
```

- It takes connections on one address and one port. It sends each one to one target, in the two directions, in parts of 64 KB at most.
- It does not read the data. The token and the pictures go through it. It stores nothing, and its log has no byte of them.
- When the PC is off, or when one side stops, it closes the two sides at once. It does not try again, and it sends nothing two times. The app then says "No connection to the PC" or "The PC does not answer", and no finger moves.

It does not make the pictures smaller. README.md tells you about the size of the pictures and the 3.0 s of a Go.

## Start

Before the start:

1. The VPN is on, on the phone, on the second machine and on the PC, with one account.
2. The service operates on the VPN address of the PC (README.md, "Start").
3. The second machine does not go to sleep. A network cable is better than Wi-Fi (see "What it costs").
4. The second machine has a folder with this repository, and Python 3.12. Other packages are not necessary.

On the second machine, in the folder of the repository, as one line:

```
nohup python3.12 bridge/passthrough.py --host VPN_ADDRESS_OF_THE_SECOND_MACHINE --port 8765 --target VPN_ADDRESS_OF_THE_PC --target-port 8765 --pid-file FOLDER/passthrough.pid >> FOLDER/passthrough.log 2>&1 < /dev/null &
```

- `tailscale ip -4` shows the VPN address of a machine. On macOS, the program is `/Applications/Tailscale.app/Contents/MacOS/Tailscale`.
- `FOLDER` is a folder for the log and the process ID. Git must not see it.
- **Give the VPN address of the PC as the target, not its address in the home network.** The data are plain HTTP. With the VPN address, the VPN also encrypts this part of the way.
- The program takes loopback, private and VPN addresses only. A name, a public address and `0.0.0.0` stop the start with exit 2. When it cannot listen there (the VPN is off, or another program has the port), it stops with exit 1.

In the app, type the VPN address of the second machine, the same port and the same token. Tap Test connection. The answer "Connected: the PC service answers" comes from the service on the PC, because the second machine has no answer of its own. You can keep this address at home.

## The limits

| Option | Default | Why |
|---|---|---|
| `--connections` | 8 | The app has one connection. On a slow network, a call that the app stopped can continue for some seconds beside the next call. One connection more than the limit is closed at once |
| `--silence` | 150 s | A connection stops when no byte moves for this time. The app waits 41 s for a plan. The service closes a connection without traffic after 120 s, so its rule comes first |
| `--reach` | 2 s | The time to connect to the PC. The shortest wait of the app is 3 s. Thus the app hears that the PC is off before its own limit |

It connects to the PC from its own ports (20000 to 23999). Other programs on the second machine can use all ports that the system gives. A test run did this for more than one minute on 2026-12-25.

## The log

Each connection gives one line when it stops. The time is its start:

```
2026-12-25T18:11:02.653 | vpn | 98587988 bytes to the target | 107376 bytes back | 214.281 s | the client ended
```

`vpn`, `private` or `loopback` tells where the caller is (`public` is possible only for a refused caller). No address is in the log. The last part tells how the connection stopped:

| Text | Meaning |
|---|---|
| `the client ended`, `the target ended` | The app or the service closed the connection. This is usual |
| `the client broke off: ...`, `the target broke off: ...` | The connection stopped without a correct end |
| `the target cannot be reached: ...` | The PC or its VPN is off, or the service does not operate |
| `silent for 150 s` | No byte moved for the time of `--silence` |
| `refused: 8 connections are open` | One connection more than `--connections` |
| `refused: only vpn callers` | The caller came from another network than the network of the own address |
| `the pass-through was stopped` | Ctrl+C or `kill` |

## Is the way direct, or does it use a relay?

The second machine makes a direct connection possible, not sure. Examine it on each new network, on the second machine:

1. `tailscale ping NAME_OF_THE_PHONE`. An answer `via DERP(...)` came through a relay. An answer `via` an address and a port came directly. The first answers can come through a relay, because the VPN looks for the direct way at the same time.
2. `tailscale status`. The line of the phone shows `direct` or `relay`. It shows them only while there is traffic.

When it stays a relay:

- **Use another network for the phone.** A relay is usual when the phone is on mobile data without IPv6, on the hotspot of another phone, or in a hotel. When the two ends have IPv6, the way is almost always direct.
- **An option for the owner: let the router send the UDP port of the VPN to the second machine.** The port is 41641, if nobody changed it. Risk: this port of the second machine is then open to the internet, and an error in the VPN program can let other persons in.
- **Another option for the owner: switch on a port-mapping protocol on the router (UPnP, NAT-PMP or PCP).** The VPN then opens the port itself. Risk: each program in the home network can then open ports, and the router does not ask.
- `tailscale netcheck` on the second machine shows what the network permits. `MappingVariesByDestIP: false`, an IPv6 address and a name behind `PortMapping` are good.
- If the way stays a relay, a Go is possible in good moments only. Play this turn by hand.

## What it costs

Measured on 2026-12-25 over the VPN. The PC and the second machine were on Wi-Fi, and other programs used all of the PC. Each cell has the median. In parentheses is the time that 9 of 10 calls did not go above.

| Part of the way | A whole picture (1,895,400 bytes) | A picture of 75,000 bytes | A call without a picture |
|---|---|---|---|
| The program itself (all on one machine) | 2 to 3 ms (4 to 13 ms) | not measured | 0.1 ms (1 ms) |
| The home network: second machine to PC, and the answer back | 0.11 to 0.38 s (0.32 to 0.81 s) | 15 to 19 ms (29 to 145 ms) | 10 to 52 ms (27 to 200 ms) |

The parts of a picture go through while the phone sends the next ones. Thus a slow phone does not wait two times. With a caller that sent at 5 Mbit/s (3.0 s for a whole picture), the second machine added 16 to 20 ms (107 to 387 ms).

**The answers of the service stay the same.** 32 recorded plays (13 in preview, 19 in auto-wave) got the same answers over the second machine and without it. The service also refused the same things: an old picture, another board, a picture that needed more than 3.0 s, a wrong token. It does not use the address of its caller. The 3.0 s of a Go count from its ticket, and the app has its own clock for the full way. Thus the time of this way counts on the two sides.

## Stop

On the second machine:

1. `ps -p "$(cat FOLDER/passthrough.pid)" -o command=` must show `passthrough.py`.
2. `kill "$(cat FOLDER/passthrough.pid)"`. The program closes the open connections, writes `ended` into the log and deletes the file with the process ID.

In a terminal window, Ctrl+C does the same. Never stop it by its name, because another program can have the same name.

When the service on the PC starts again, do nothing here. The next connection goes to the new service.

## Start at login on macOS: a proposal, NOT installed

This is a LaunchAgent of the user. It does not need an administrator. The owner decides if it is installed. The file is `~/Library/LaunchAgents/local.autospinner.passthrough.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>local.autospinner.passthrough</string>
  <key>ProgramArguments</key>
  <array>
    <string>PATH_OF_PYTHON_3.12</string>
    <string>PATH_OF_THE_REPOSITORY/bridge/passthrough.py</string>
    <string>--host</string><string>VPN_ADDRESS_OF_THE_SECOND_MACHINE</string>
    <string>--port</string><string>8765</string>
    <string>--target</string><string>VPN_ADDRESS_OF_THE_PC</string>
    <string>--target-port</string><string>8765</string>
    <string>--pid-file</string><string>FOLDER/passthrough.pid</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>StandardOutPath</key><string>FOLDER/passthrough.log</string>
  <key>StandardErrorPath</key><string>FOLDER/passthrough.log</string>
</dict>
</plist>
```

- On: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.autospinner.passthrough.plist`. Off: `launchctl bootout gui/$(id -u)/local.autospinner.passthrough`.
- `KeepAlive` starts the program again after an exit that is not 0. At login, the VPN is possibly not on. Then the program stops with exit 1, and macOS tries again after 10 s. After `kill` (exit 0) it stays off until the next login.
- It starts at the login of the user, not at the start of the machine.
- macOS asks for a permission before such an agent connects to an address of the home network. The VPN address of the PC is not such an address.
- Nobody has tried this file with `launchctl`. Its syntax passed `plutil -lint`.

## Tests

`python bridge/test_passthrough.py` uses the loopback only. It has pictures in the two directions (byte for byte), a target that is off or gives no answer, a side that stops in the middle, the limits, each kind of address, the real transport of the service with and without the pass-through, and a log without a byte of the traffic.
