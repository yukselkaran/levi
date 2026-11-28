# levi

levi is a simple TCP port scanner that I wrote in Python while learning
networking. It takes an IP address or a hostname, tries to connect to the
ports I give it, and tells me which ones are open, closed or filtered.

I built it with only Python's standard library (`socket`, `argparse`, `errno`,
`concurrent.futures`, `sys`, `datetime`), because I wanted to see how a port
scanner works from the inside instead of just using one.

> [!WARNING]
> **Please read this before using levi.**
>
> I made this tool to learn, not to attack anyone. Only scan your own devices
> or systems you have written permission to scan. Scanning other people's
> systems without permission is illegal in many countries.
>
> This project is shared "as is", for educational purposes only. I accept no
> responsibility for any misuse or damage caused by this tool. Anyone who
> uses levi does so at their own risk and is fully responsible for making
> sure they have permission to scan their target.

---

## What It Does

- Scans a single port, a list of ports or a range (`80`, `22,80,443`,
  `1-1024`, `22,80-85`)
- Scans many ports at the same time with threads
- Tells apart **open**, **closed** and **filtered** ports
- Turns a hostname into an IP address before scanning
- Shows the usual service name for open ports (like `ssh` or `http`)
- Lets you change how long it waits for each port

## How to Run

You only need Python 3. Nothing else to install.

```bash
git clone https://github.com/yukselkaran/cybersecurity-roadmap.git
cd cybersecurity-roadmap/levi
python3 levi.py <target> [-p PORTS] [-t TIMEOUT] [-T THREADS]
```

| Argument | What it means | Default |
|---|---|---|
| `target` | The IP address or hostname to scan | (required) |
| `-p`, `--ports` | Which ports to scan: `80`, `22,80,443`, `1-1024` | `1-1024` |
| `-t`, `--timeout` | How many seconds to wait for each port | `0.5` |
| `-T`, `--threads` | How many ports to scan at the same time | `100` |

Some examples:

```bash
python3 levi.py 127.0.0.1
python3 levi.py 127.0.0.1 -p 22,80,443
python3 levi.py localhost -p 1-65535 -T 200
```

## Testing It on My Own Computer

The easiest way to see levi working is to open a port yourself and then find
it. I start a small web server in one terminal:

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

`--bind 127.0.0.1` keeps the server reachable only from my own computer, so
nobody else on the same Wi-Fi can see my files.

Then I scan around that port in another terminal:

```bash
python3 levi.py 127.0.0.1 -p 7990-8010
```

And levi finds it:

```
==================================================
  levi — port scanner
==================================================
  Target           : 127.0.0.1
  IP               : 127.0.0.1
  Ports to scan    : 21
  Threads          : 100
  Started at       : 2026-11-28 13:54:14
--------------------------------------------------
[+]  8000/tcp  open   unknown
--------------------------------------------------
[✓] 1 open port detected: 8000
[i] Closed: 20  |  Filtered: 0
[i] Duration: 0.01 sec
```

The service name comes from the operating system's own list, so it changes
between systems: Linux says `unknown` for port 8000, macOS says `irdmi`. In
both cases the real service is a Python web server. When I stop the server
with `Ctrl+C` and scan again, port 8000 is gone.

To see a **filtered** result, I scan `192.0.2.1`. This address is reserved
for documentation and testing (RFC 5737) and belongs to no real machine, so
packets sent to it never get an answer, just like a port behind a firewall:

```bash
python3 levi.py 192.0.2.1 -p 80-82 -T 3
```

All three ports come back as filtered, and the scan takes about as long as
the timeout, because levi waits for an answer that never comes.

If I give it something wrong, it tells me instead of crashing:

```
$ python3 levi.py 127.0.0.1 -p 80-20
[!] Invalid port expression: '80-20'

$ python3 levi.py 127.0.0.1 -T 0
levi: error: --threads must be at least 1
```

---

## How It Works

The code is split into small functions. Each one does one job, and `main()`
calls them in order:

```
main()
 ├── parse_args()        reads what I typed in the terminal
 ├── resolve_target()    turns the name into an IP
 ├── parse_ports()       turns the port text into a list of numbers
 ├── print_banner()      prints the header
 ├── scan_all()          gives every port to a pool of threads
 │     scan_port()          open, closed or filtered?
 │     get_service_name()   if open, what is it usually called?
 └── print_summary()     prints the open ports, the closed and filtered counts
                         and how long it took
```

### Turning a name into an IP

Computers connect with IP addresses, not names. So before scanning, levi uses
`socket.gethostbyname()` to turn something like `google.com` into an IP
address. I was surprised by how much happens behind this one line:

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'Helvetica, Arial, sans-serif','fontSize':'15px','lineColor':'#1e3a8a','edgeLabelBackground':'#ffffff','primaryTextColor':'#0b1f44'}}}%%
flowchart LR
    A(["gethostbyname<br/>('google.com')"]) --> B{"1. Already<br/>an IP?"}
    B -- Yes --> R1["Return as-is<br/>no DNS query"]
    B -- No --> C{"2. In<br/>/etc/hosts?"}
    C -- Yes --> R2["Return IP<br/>from the file"]
    C -- No --> D{"3. In OS<br/>DNS cache?"}
    D -- Yes --> R3["Return<br/>cached IP"]
    D -- No --> E["4. Ask DNS server<br/>router / ISP<br/>UDP · port 53"]
    E --> F["5. Recursive lookup<br/>root → .com →<br/>google.com servers"]
    F --> G["6. Cache the answer<br/>return as string"]
    G --> H(["'142.250.184.142'"])

    classDef io fill:#0b1f44,stroke:#0b1f44,color:#ffffff,stroke-width:2px
    classDef decision fill:#ffffff,stroke:#0b1f44,color:#0b1f44,stroke-width:2px
    classDef step fill:#dbe4f3,stroke:#1e3a8a,color:#0b1f44,stroke-width:1.5px
    classDef shortcut fill:#ffffff,stroke:#5b7bb8,color:#1e3a8a,stroke-width:1.5px,stroke-dasharray:5 3

    class A,H io
    class B,C,D decision
    class E,F,G step
    class R1,R2,R3 shortcut
    linkStyle default stroke:#1e3a8a,stroke-width:2px
```

1. If I already gave it an IP, it just gives it back. No DNS needed.
2. It checks the `/etc/hosts` file on my computer.
3. It checks if the OS already looked up this name recently (DNS cache).
4. If not, it sends a small UDP packet on port 53 to the DNS server
   (usually my router or my internet provider).
5. If that server doesn't know, it asks the root servers, then the `.com`
   servers, then Google's own servers.
6. The answer comes back to Python as a string like `'142.250.184.142'`.
   (Big sites have many servers, so the IP can be different for you.)

If the name can't be found, Python raises `socket.gaierror`, and levi prints
a message and stops.

### Open, closed or filtered

For every port, levi opens a TCP socket and calls `connect_ex()`. This starts
the TCP **3-way handshake**, and the answer decides the port's status:

```
levi  ──SYN──────►  target
levi  ◄──SYN/ACK──  target    → OPEN: something is listening
levi  ◄──RST──────  target    → CLOSED: nothing is listening
levi  ... no reply ...        → FILTERED: a firewall dropped the packet
```

`connect_ex()` doesn't raise an error. It returns a number, and levi reads it:

| `connect_ex()` returns | Status |
|---|---|
| `0` | open |
| `errno.ECONNREFUSED` | closed |
| anything else (for example a timeout) | filtered |

The number for "connection refused" is `111` on Linux and `61` on macOS, so I
compare it with the name `errno.ECONNREFUSED` instead of a number. That way
the same code works on both systems.

I open the socket with `with`, so it closes by itself when the block ends.
Without this, scanning 1000 ports would leave 1000 sockets open.

This kind of scan is called a **TCP connect scan**. It is the same thing
`nmap -sT` does.

### Finding the service name

When a port is open, levi calls `socket.getservbyport()`. It takes a port
number and returns the name of the service usually assigned to that port, by
looking it up in a local list (`/etc/services`).

This is only a guess. It doesn't ask the port what is really running there.
If someone runs SSH on port 2222, levi won't know it is SSH.

---

## Completed Features

### Multithreaded Scanning

levi can now scan many ports at the same time. You can choose how many with
the `-T` / `--threads` option (default: `100`):

```bash
python3 levi.py 127.0.0.1 -p 1-1024 -T 50
```

#### Benchmark

To test the worst case, I simulated a host behind a firewall that silently
drops every packet. Each of the 200 ports waits the full 0.5 second timeout
before levi gives up on it.

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'Helvetica, Arial, sans-serif','xyChart':{'plotColorPalette':'#1e3a8a','titleColor':'#0b1f44','xAxisLabelColor':'#0b1f44','yAxisLabelColor':'#0b1f44','xAxisTitleColor':'#0b1f44','yAxisTitleColor':'#0b1f44','xAxisLineColor':'#0b1f44','yAxisLineColor':'#0b1f44','xAxisTickColor':'#0b1f44','yAxisTickColor':'#0b1f44'}}}}%%
xychart-beta
    title "Scan time for 200 filtered ports (lower is better)"
    x-axis "Threads" ["1", "10", "25", "50", "100", "200"]
    y-axis "Seconds" 0 --> 105
    bar [100.06, 10.01, 4.01, 2.01, 1.01, 0.52]
```

| Threads | Scan time | Speedup |
|:---:|:---:|:---:|
| 1 | 100.06 s | 1x |
| 10 | 10.01 s | 10x |
| 25 | 4.01 s | 25x |
| 50 | 2.01 s | 50x |
| 100 | **1.01 s** | **~99x** |
| 200 | 0.52 s | ~192x |

#### What Changed in Practice

- **Slow targets are now fast.** A scan that took over a minute and a half
  now finishes in about one second. levi spends almost all of its time
  waiting for answers, and now it waits for many ports at once instead of
  one by one.

- **More threads stop helping at some point.** Once there are as many threads
  as ports, every port is already being scanned at the same time, so adding
  more does nothing. On real networks the gain flattens out even earlier
  because of network and system limits. I saw the same thing in my
  Murciélago benchmark, where the speedup stopped at around 25 workers.

- **Scanning `localhost` got a little slower.** A full scan of all 65535 ports
  on my own computer took 3.41 s with 1 thread and 4.47 s with 100 threads.
  Closed ports on `localhost` answer instantly, so there is nothing to wait
  for, and managing the threads only adds extra work. Threads help when
  there is waiting, not when there isn't.

- **Open ports can appear out of order.** Each port is printed as soon as its
  scan finishes, so `8080` can show up before `8000`. The summary at the end
  is always sorted.

- **Too many threads can give wrong results.** Every thread opens a socket,
  and the operating system limits how many files and sockets a program can
  have open at once. On macOS this limit is often 256 (check yours with
  `ulimit -n`). If you go over it, new sockets can't be opened and those
  ports are wrongly reported as filtered. A value between 50 and 200 is a
  safe choice.

> The benchmark uses a simulated firewall, so it shows the best possible
> speedup. Results on a real network will be lower and depend on the
> network and the target.

### Open / Closed / Filtered Detection

Before, levi only said whether a port was open or not. Now it reads the
result of `connect_ex()` and puts every port into one of three groups (see
[Open, closed or filtered](#open-closed-or-filtered)). The summary shows how
many ports were in each group:

```
[✓] 1 open port detected: 8000
[i] Closed: 7  |  Filtered: 1
```

This matters because the two "not open" answers mean different things:

- **Closed** means the machine is there and answered, but no program is
  listening on that port.
- **Filtered** means something, usually a firewall, is hiding the port.
  levi can't tell if a program is behind it.

Filtered ports are also the slow ones: levi has to wait the full timeout for
each of them, which is exactly why threading helps so much.

---

## What It Can't Do (Yet)

- It only scans TCP, not UDP
- It only works with IPv4
- Service names are guesses based on the port number

## What I Want to Add Next

- [x] Scan many ports at the same time with threads
- [x] Show "closed" and "filtered" separately
- [ ] Scan the most common ports with `--top-ports N`
- [ ] Save results to a file with `-o`
- [ ] Show a progress indicator during long scans
- [ ] Banner grabbing, to see what is really running on a port
- [ ] UDP scanning with `--udp`

## What I Learned

- **Sockets:** A socket is one end of a connection between two programs.
  With `AF_INET` and `SOCK_STREAM`, it means IPv4 and TCP.
- **TCP handshake:** An open port answers with SYN/ACK, a closed port answers
  with RST, and a filtered port doesn't answer at all.
- **`connect()` vs `connect_ex()`:** `connect()` raises an error when it
  fails, `connect_ex()` returns an error code instead. That makes it easier
  to use in a loop.
- **`errno`:** Error codes are different on Linux and macOS, so I compare
  them by name (`errno.ECONNREFUSED`) instead of by number.
- **DNS:** Turning a name into an IP goes through `/etc/hosts`, the DNS cache
  and DNS servers, and DNS uses UDP on port 53.
- **Ports:** Port numbers go from 1 to 65535, because the port field in the
  TCP header is 16 bits.
- **Threads:** Threads help when a program spends its time waiting, like
  levi waiting for network answers. In Python only one thread runs Python
  code at a time (the GIL), but a thread that is waiting for the network
  lets the others run.
- **Thread pools:** `ThreadPoolExecutor` creates a fixed number of threads
  and reuses them, instead of creating one thread for every port.
  `as_completed()` gives back the results in the order they finish.
- **Sharing data between threads:** Only the main thread writes to the
  results, and the worker threads only return values. So no lock is needed.
- **`argparse`:** Everything from the command line comes in as text, so I
  need `type=float` and `type=int` to turn values into numbers.
- **`with` blocks:** They close the socket for me, even if something goes
  wrong.
- **Python vs C:** For this tool, most of the time is spent waiting for the
  network, not computing. So Python is fast enough, and it let me focus on
  how TCP works instead of memory management.

## License

MIT License. See [LICENSE](../LICENSE).
