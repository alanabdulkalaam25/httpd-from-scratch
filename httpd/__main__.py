from .server import HTTPServer
from .config import ServerConfig

__all__ = ["HTTPServer", "ServerConfig"]

from .config import parse_args


def main() -> None:
    HTTPServer(parse_args()).serve_forever()


if __name__ == "__main__":
    main()
