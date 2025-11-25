# agent.py

import asyncio
import yaml
from core.loop import AgentLoop
from core.session import MultiMCP
from core.context import MemoryItem, AgentContext
import datetime
from pathlib import Path
import json
import re

def log(stage: str, msg: str):
    """Simple timestamped console logger."""
    now = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] [{stage}] {msg}")

async def main():
    print("🧠 Cortex-R Agent Ready")
    current_session = None
    
    with open("config/profiles.yaml", "r") as f:
        profile = yaml.safe_load(f)
    
    mcp_servers_list = profile.get("mcp_servers", [])
    mcp_servers = {server["id"]: server for server in mcp_servers_list}
    
    multi_mcp = MultiMCP(server_configs=list(mcp_servers.values()))
    await multi_mcp.initialize()
    
    try:
        while True:
            user_input = input("🧑 What do you want to solve today? → ")
            
            if user_input.lower() == 'exit':
                break
            
            if user_input.lower() == 'new':
                current_session = None
                continue
            
            # Start fresh context for each new query
            context = AgentContext(
                user_input=user_input,
                session_id=current_session,
                dispatcher=multi_mcp,
                mcp_server_descriptions=mcp_servers,
            )
            
            if not current_session:
                current_session = context.session_id
            
            # Run agent - it will handle FURTHER_PROCESSING_REQUIRED internally
            agent = AgentLoop(context)
            result = await agent.run()
            
            if isinstance(result, dict):
                answer = result["result"]
                source = result.get("source", "new_answer")
                
                if "FINAL_ANSWER:" in answer:
                    final_text = answer.split('FINAL_ANSWER:')[1].strip()
                    if source == "historical_memory" or source == "historical_memory_calculated":
                        print(f"\n💡 Final Answer (from historical memory): {final_text}")
                        if "historical_context" in result:
                            print(f"\n📚 Historical Context:\n{result['historical_context']}")
                    else:
                        print(f"\n💡 Final Answer: {final_text}")
                else:
                    print(f"\n💡 Final Answer: {answer}")
            else:
                print(f"\n💡 Final Answer: {result}")
    
    except KeyboardInterrupt:
        print("\n👋 Received exit signal. Shutting down...")

if __name__ == "__main__":
    asyncio.run(main())

# Find the ASCII values of characters in INDIA and then return sum of exponentials of those values.
# How much Anmol singh paid for his DLF apartment via Capbridge?
# What do you know about Don Tapscott and Anthony Williams?
# What is the relationship between Gensol and Go-Auto?
# which course are we teaching on Canvas LMS? "H:\DownloadsH\How to use Canvas LMS.pdf"
# Summarize this page: https://theschoolof.ai/
# What is the log value of the amount that Anmol singh paid for his DLF apartment via Capbridge?
