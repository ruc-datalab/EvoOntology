#!/usr/bin/env python3
"""Implementation for the bird.run_agent module."""

import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))      # project root -> evoontology package

from benchmarks.bird.config import ExperimentConfig
from benchmarks.bird.run_context import build_mcp_configs, semantic_store


async def main():
    import argparse
    parser = argparse.ArgumentParser(description="BIRD ReAct Agent - single-question run")
    parser.add_argument("--config", required=True, help="Path to the YAML configuration file")
    parser.add_argument("--db-path", required=True, help="Path to the SQLite database file")
    parser.add_argument("--question", required=True, help="Natural-language question")
    parser.add_argument("--db-id", default="", help="Database ID used to locate the ontology layer")
    parser.add_argument("--llm-provider", default="", help="LLM provider override")
    parser.add_argument("--model", default="", help="Model name override")
    parser.add_argument("--api-key", default="", help="API key override")
    parser.add_argument("--base-url", default="", help="API base URL override")
    parser.add_argument("--temperature", type=float, default=-1.0,
                        help="Temperature override (default: 0)")
    parser.add_argument("--split", default="",
                        help="Split label recorded in the trajectory (e.g. train/test)")
    parser.add_argument("--semantic-version", default="",
                        help="Explicit semantic version to use (overrides the config)")
    args = parser.parse_args()


    config = ExperimentConfig.from_yaml(args.config)
    if args.semantic_version:
        config.semantic.version = args.semantic_version


    db_id = args.db_id or Path(args.db_path).stem
    store_path = ""
    semantic_version = ""
    semantic_manifest = ""
    if config.semantic.enabled:
        from benchmarks.bird.tceo.runtime import BIRDSemanticLayer

        store_path = semantic_store(config, db_id)
        try:
            layer = BIRDSemanticLayer(store_path, version=config.semantic.version)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        semantic_version = layer.version
        semantic_manifest = layer.manifest(db_id=db_id)
        print(f"Ontology layer loaded: {store_path}")
        print(f"  {layer.loader.stats()}")
    elif config.semantic.version:
        parser.error("A semantic version requires an enabled semantic layer")

    mcp_configs = build_mcp_configs(config, db_id, args.db_path, store_path, semantic_version)

    provider = args.llm_provider or config.agent.provider
    model = args.model or config.agent.model
    temperature = args.temperature if args.temperature >= 0 else config.agent.temperature


    from benchmarks.bird.agent.llm_providers import create_llm_provider
    llm = create_llm_provider(
        provider,
        model=model,
        temperature=temperature,
        api_key=args.api_key or os.getenv(config.agent.api_key_env) or None,
        base_url=args.base_url or config.agent.base_url or None,
    )
    print(f"LLM: {llm.get_provider_name()}")

    from benchmarks.bird.tool_server.mcp_client import MCPClientManager
    mcp_client = MCPClientManager()
    ok = await mcp_client.connect_to_servers(mcp_configs)
    if not ok:
        print("❌ Could not connect to any MCP server")
        return


    from benchmarks.bird.agent.data_agent import BIRDReActAgent
    agent = BIRDReActAgent(
        llm_provider=llm,
        mcp_client=mcp_client,
        max_turns=config.agent.max_turns,
        semantic_manifest=semantic_manifest,
    )

    try:

        session = await agent.start_session(
            question=args.question,
            db_id=db_id,
            db_path=args.db_path,
        )
        print(f"\nQuestion: {args.question}")
        print(f"Condition: {config.condition}")
        print(f"{'='*60}")

        await agent.run()

        print(f"\n{'='*60}")
        print(f"Completed: {session.completed}")
        print(f"Total turns: {session.total_turns}")
        print(f"Semantic tool calls: {agent.semantic_call_count}")
        print(f"Predicted SQL:\n{session.pred_sql}")


        if session.pred_sql:
            try:
                from benchmarks.bird.tool_server.sqlite_mcp import SQLiteMCPServer
                sqlite = SQLiteMCPServer(args.db_path)
                result = sqlite._execute_query(session.pred_sql)
                print(f"\nExecution result: {json.dumps(result, ensure_ascii=False, default=str)[:300]}")
            except Exception as e:
                print(f"\nExecution failed: {e}")

        if config.semantic.enabled:
            from benchmarks.bird.trajectory_recorder import record_trajectory

            record_trajectory(
                store_path,
                db_id=db_id,
                question=args.question,
                split=args.split,
                messages=agent.export_trace().get("messages", []),
                final_answer=session.pred_sql,
                task_status="completed",
                ontology_version=semantic_version,
            )

    finally:
        await mcp_client.close()


if __name__ == "__main__":
    asyncio.run(main())
