import argparse
import json
import sys

from .replay import Replay, read_observations
from .server import ROOT, make_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Andén · pronóstico de demanda de bicicletas")
    parser.add_argument("--port", type=int, default=8762, help="puerto local (0 elige uno libre)")
    parser.add_argument("--report", action="store_true", help="imprimir la evaluación en JSON y salir")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("El puerto debe estar entre 0 y 65535.")
    try:
        replay = Replay(read_observations(ROOT / "data" / "day.csv"))
        if args.report:
            print(json.dumps(replay.evaluation, ensure_ascii=False, indent=2))
            return
        with make_server(replay, args.port) as server:
            print(f"Andén disponible en http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as exc:
        sys.exit(f"No se pudo iniciar Andén. {exc}")


if __name__ == "__main__":
    main()
