import base64
import json
import sys

from PIL import UnidentifiedImageError

from ..privacy import safe_text
from .registry import INPUT_LIMIT, Registry


def main():
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
        if sys.platform == "linux":
            resource.setrlimit(resource.RLIMIT_AS, (800 * 1024 * 1024,) * 2)
    except (ImportError, OSError, ValueError):
        pass
    try:
        name = json.loads(sys.stdin.buffer.readline(4096))
        raw = sys.stdin.buffer.read(INPUT_LIMIT + 1)
        preview = Registry().read(name, raw)
        result = {"mime": preview.mime, "detail": preview.detail, "text": preview.text,
                  "image": base64.b64encode(preview.image).decode() if preview.image else None}
    except (ValueError, PermissionError, UnidentifiedImageError) as error:
        result = {"error": safe_text(str(error), 300)}
    except Exception as error:
        result = {"error": f"Could not decode the file ({type(error).__name__})."}
    sys.stdout.write(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
