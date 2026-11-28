import argparse
import errno
import socket
import sys
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

DEFAULT_PORTS = "1-1024"
DEFAULT_TIMEOUT = 0.5  # second
DEFAULT_THREADS = 100  # ports scanned at the same time


def parse_args():
    parser = argparse.ArgumentParser(prog="levi")
    parser.add_argument("target",help="Target IP or hostname (ex. 127.0.0.1)")
    parser.add_argument("-p", "--ports",default=DEFAULT_PORTS,help=f"Ports: 80 | 22,80,443 | 1-1024 (default: {DEFAULT_PORTS})")
    parser.add_argument("-t", "--timeout",type=float,default=DEFAULT_TIMEOUT,help=f"Waiting time per port, second (default: {DEFAULT_TIMEOUT})")
    parser.add_argument("-T", "--threads",type=int, default=DEFAULT_THREADS,help=f"How many ports to scan at the same time (default: {DEFAULT_THREADS})")
    args = parser.parse_args()
    if args.threads < 1: # at least one thread is needed to scan
        parser.error("--threads must be at least 1")
    return args

def resolve_target(target):
    try:
        return socket.gethostbyname(target)
    except socket.gaierror:
        print(f"[!] '{target}' could not be resolved. Check the address.")
        sys.exit(1)

def parse_ports(port_str):
    ports = []
    try:
        for part in port_str.split(","):
            part = part.strip()
            if not part: # if its empty
                continue

            if "-" in part: # port interval
                start, end = part.split("-", 1)
                start, end = int(start), int(end)
                if start > end:
                    raise ValueError
                ports.extend(range(start, end + 1))

            else:
                ports.append(int(part)) # single port

    except ValueError:
        print(f"[!] Invalid port expression: '{port_str}'")
        sys.exit(1)

    for port in ports: # check that every port is in the valid range
        if not 1 <= port <= 65535:
            print(f"[!] Port has to be between 1-65535: {port}")
            sys.exit(1)

    if not ports: # if the list is empty
        print("[!] No ports to scan.")
        sys.exit(1)

    return sorted(set(ports))  # delete the repetitions and sort (default is from smaller value >> bigger)


def scan_port(ip, port, timeout):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock: # tries to connect a tcp connection to given ip's specified port
            # when a socket is opened using "with" (also its called as context manager in net) it close socket after the block is ended anyway
            sock.settimeout(timeout) # if no answer arrive wait for 'timeout' unit
            code = sock.connect_ex((ip, port)) # starts the 3-way handshake; returns 0 on success, otherwise an error code
            if code == 0: # handshake completed, something is listening
                return "open"
            elif code == errno.ECONNREFUSED: # target answered with RST (111 on Linux, 61 on macOS)
                return "closed"
            else: # no answer in time, probably a firewall
                return "filtered"
    except OSError: # if a network error occurs, the program doesn't crash and marks the port as filtered
        return "filtered"

def get_service_name(port):
    try:
        return socket.getservbyport(port, "tcp") # takes a port number and returns the name of the service usually assigned to that port by looking it up in a local list /etc/services.
    except OSError:
        return "unknown"

def scan_all(ip, ports, timeout, threads):
    results = {} # port >> "open" / "closed" / "filtered"

    with ThreadPoolExecutor(max_workers=threads) as executor: # opens a pool of worker threads
        futures = {}
        for port in ports: # give every port to the pool as a separate job
            future = executor.submit(scan_port, ip, port, timeout)
            futures[future] = port # remember which job is which port

        for future in as_completed(futures): # take each job as soon as it finishes
            port = futures[future]
            status = future.result() # the status that scan_port returned
            results[port] = status

            if status == "open":
                service = get_service_name(port)
                print(f"[+] {port:>5}/tcp  open   {service}")

    return results

def print_banner(target, ip, ports, threads):
    print("=" * 50)
    print("  levi — port scanner")
    print("=" * 50)
    print(f"  Target           : {target}")
    print(f"  IP               : {ip}")
    print(f"  Ports to scan    : {len(ports)}")
    print(f"  Threads          : {threads}")
    print(f"  Started at       : {datetime.now():%Y-%m-%d %H:%M:%S}")
    print("-" * 50)

def print_summary(results, start_time):
    duration = datetime.now() - start_time

    open_ports = []
    closed = 0
    filtered = 0

    for port, status in results.items(): # go through every port and its status
        if status == "open":
            open_ports.append(port)
        elif status == "closed":
            closed += 1
        else:
            filtered += 1

    open_ports.sort() # results come in random order, so sort the open ports

    print("-" * 50)

    if open_ports:
        port_list = ""
        for port in open_ports: # concatenate port numbers >> "8000, 8080, 9999"
            if port_list != "":
                port_list += ", "
            port_list += str(port)

        if len(open_ports) == 1: # singular or plural
            word = "port"
        else:
            word = "ports"

        print(f"[✓] {len(open_ports)} open {word} detected: {port_list}")
    else:
        print("[-] No open ports detected.")

    print(f"[i] Closed: {closed}  |  Filtered: {filtered}")
    print(f"[i] Duration: {duration.total_seconds():.2f} sec")

def main():
    args = parse_args() # listen the cli.

    ip = resolve_target(args.target) # turns name into ip.
    ports = parse_ports(args.ports) # turns port string into a list

    print_banner(args.target, ip, ports, args.threads)
    start_time = datetime.now()

    results = scan_all(ip, ports, args.timeout, args.threads) # scans ports in parallel

    print_summary(results, start_time)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[!] Scan stopped by the user.")
        sys.exit(0)
