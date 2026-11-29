"""Runtime context shared by BIRD evaluation entry points."""

from pathlib import Path

from benchmarks.bird.config import SEMANTIC_LAYER_DIR, ExperimentConfig
from evoontology import SemanticStore


def semantic_store(config: ExperimentConfig, db_id: str) -> str:
    return str(Path(config.semantic.store_path or SEMANTIC_LAYER_DIR / db_id).resolve())


def pin_version(store_path: str, version: str) -> str:
    selected, _ = SemanticStore.load_records(store_path, version=version or None)
    return selected


def build_mcp_configs(config: ExperimentConfig, db_id: str, db_path: str,
                      store_path: str, version: str) -> list[dict]:
    configs = []
    for server in config.mcp_servers:
        module = str(server.get("module", ""))
        kind = Path(module.replace("\\", "/")).stem if module.endswith(".py") else module.rsplit(".", 1)[-1]
        args = list(server.get("args", []))
        placeholders = {"--db-path": db_path, "--db-id": db_id}
        overrides = {}
        if kind == "semantic_mcp" and store_path:
            overrides["--store"] = store_path
        if kind == "sqlite_mcp" and store_path:
            overrides["--semantic-store"] = store_path
        if kind in {"semantic_mcp", "sqlite_mcp"} and version:
            overrides["--version"] = version

        found_version = False
        for i, arg in enumerate(args):
            if not isinstance(arg, str):
                continue
            option, equals, _ = arg.partition("=")
            if option in overrides:
                if equals:
                    args[i] = f"{option}={overrides[option]}"
                else:
                    args[i + 1] = overrides[option]
                found_version |= option == "--version"
            elif option in placeholders and not equals and args[i + 1] in ("", None):
                args[i + 1] = placeholders[option]

        if kind in {"semantic_mcp", "sqlite_mcp"} and version and not found_version:
            args.extend(["--version", version])
        configs.append({**server, "args": args})
    return configs
