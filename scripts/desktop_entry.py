import sys

from openpilot.files.worker import main as file_main
from openpilot.ipc import main as worker_main

if __name__ == "__main__":
    if sys.argv[1:] == ["--ipc-worker"]:
        worker_main()
    elif sys.argv[1:] == ["--file-worker"]:
        file_main()
    else:
        from openpilot.desktop_ui import main as desktop_main

        raise SystemExit(desktop_main())
