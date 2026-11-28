"""Attach an already opened slave PTY to the session before launching the shell."""
import fcntl
import os
import sys
import termios

if __name__ == "__main__":
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    executable, *arguments = sys.argv[1:]
    os.execv(executable, [executable, *arguments])
