#!/usr/bin/python3
import socket
import sys
from pathlib import Path

with socket.socket(socket.AF_UNIX) as client:
    client.settimeout(9)
    client.connect(str(Path(__file__).with_name("return.sock")))
    client.sendall(sys.argv[1].encode("utf-8"))
    client.shutdown(socket.SHUT_WR)
    sys.exit(0 if client.recv(1) == b"1" else 1)
