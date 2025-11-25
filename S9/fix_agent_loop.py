#!/usr/bin/env python3
"""
Auto-fix script for agent loop max steps issue.
This script directly replaces the broken loop.py with the fixed version.
Run this from your project root directory.
"""

import os
import sys
from pathlib import Path

# The FIXED loop.py code
FIXED_LOOP_CODE = '''# core/loop.py - COMPLETELY REWRITTEN FOR CLARITY

import asyncio
from modules.perception import run_perception
from modules.decision import generate_plan
from modules.action import run_python_sandbox
from modules.model_manager import ModelManager
from core.session import MultiMCP
from core.strategy import select_decision_prompt_path
from core.context import AgentContext
from modules.tools import summarize_tools
import re

try:
    from agent import log
except ImportError:
    import datetime
    def log(stage: str, msg: str):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"[{now}] [{stage}] {msg}")

class AgentLoop:
    def __init__(self, context: AgentContext):
        self.context = context
        self.mcp = self.context.dispatcher
        self.model = ModelManager()

    async def run(self):
        max_steps = self.context.agent_profile.strategy.max_steps
        max_lifelines = self.context.agent_profile.strategy.max_lifelines_per_step
        
        for step in range(max_steps):
            print(f"🔁 Step {step+1}/{max_steps} starting...")
            self.context.step = step
            
            # ✅ CRITICAL: Within each step, keep retrying with same lifelines
            # until we get FINAL_ANSWER or exhaust lifelines
            lifelines_left = max_lifelines
            
            while lifelines_left >= 0:
                # === Perception ===
                user_input_override = getattr(self.context, "user_input_override", None)
                perception = await run_perception(
                    context=self.context, 
                    user_input=user_input_override or self.context.user_input
                )
                print(f"[perception] {perception}")
                
                selected_servers = perception.selected_servers
                
                # Fallback: if no servers selected, use all available servers
                if not selected_servers:
                    log("loop", "⚠️ No servers selected, falling back to all available servers")
                    selected_servers = list(self.mcp.server_tools.keys())
                    log("loop", f"→ Using all servers: {selected_servers}")
                
                selected_tools = self.mcp.get_tools_from_servers(selected_servers)
                
                if not selected_tools:
                    log("loop", "⚠️ No tools selected — aborting step.")
                    break
                
                # === Planning ===
                tool_descriptions = summarize_tools(selected_tools)
                prompt_path = select_decision_prompt_path(
                    planning_mode=self.context.agent_profile.strategy.planning_mode,
                    exploration_mode=self.context.agent_profile.strategy.exploration_mode,
                )
                
                plan = await generate_plan(
                    user_input=self.context.user_input,
                    perception=perception,
                    memory_items=self.context.memory.get_session_items(),
                    tool_descriptions=tool_descriptions,
                    prompt_path=prompt_path,
                    step_num=step + 1,
                    max_steps=max_steps,
                )
                
                print(f"[plan] {plan}")
                
                # === Execution ===
                if re.search(r"^\\s*(async\\s+)?def\\s+solve\\s*\\(", plan, re.MULTILINE):
                    print("[loop] Detected solve() plan — running sandboxed...")
                    self.context.log_subtask(tool_name="solve_sandbox", status="pending")
                    result = await run_python_sandbox(plan, dispatcher=self.mcp)
                    
                    if isinstance(result, str):
                        result = result.strip()
                        
                        # ✅ CASE 1: FINAL_ANSWER - DONE!
                        if result.startswith("FINAL_ANSWER:"):
                            self.context.final_answer = result
                            self.context.update_subtask_status("solve_sandbox", "success")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox"],
                            )
                            log("loop", "✅ FINAL_ANSWER obtained - returning immediately")
                            return {"status": "done", "result": self.context.final_answer}
                        
                        # ✅ CASE 2: FURTHER_PROCESSING_REQUIRED - MOVE TO NEXT STEP
                        elif result.startswith("FURTHER_PROCESSING_REQUIRED:"):
                            content = result.split("FURTHER_PROCESSING_REQUIRED:")[1].strip()
                            self.context.user_input_override = (
                                f"Original user task: {self.context.user_input}\\n\\n"
                                f"Your last tool produced this result:\\n\\n"
                                f"{content}\\n\\n"
                                f"If this fully answers the task, return:\\n"
                                f"FINAL_ANSWER: your answer\\n\\n"
                                f"Otherwise, return the next FUNCTION_CALL."
                            )
                            
                            log("loop", f"📨 Intermediate result: {content[:80]}...")
                            log("loop", f"🔁 BREAKING to next step ({step+2}/{max_steps}) for continued processing...")
                            
                            self.context.update_subtask_status("solve_sandbox", "pending")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox", "further_processing"],
                            )
                            
                            # ✅ BREAK from inner while loop to move to NEXT STEP
                            # The user_input_override is preserved for next step
                            break
                        
                        # ✅ CASE 3: ERROR - RETRY
                        elif result.startswith("[sandbox error:"):
                            log("loop", f"❌ Sandbox error - retrying...")
                            lifelines_left -= 1
                            if lifelines_left < 0:
                                log("loop", "❌ No more lifelines in this step")
                                break
                            continue
                        
                        # ✅ CASE 4: UNEXPECTED FORMAT - TREAT AS FINAL ANSWER
                        else:
                            self.context.final_answer = f"FINAL_ANSWER: {result}"
                            self.context.update_subtask_status("solve_sandbox", "success")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox"],
                            )
                            log("loop", "✅ Treating output as final answer")
                            return {"status": "done", "result": self.context.final_answer}
                    
                    else:
                        # Non-string result
                        self.context.final_answer = f"FINAL_ANSWER: {result}"
                        self.context.update_subtask_status("solve_sandbox", "success")
                        log("loop", "✅ Treating output as final answer")
                        return {"status": "done", "result": self.context.final_answer}
                
                else:
                    # Invalid plan format
                    log("loop", f"⚠️ Invalid plan format - retrying... Lifelines: {lifelines_left-1}")
                    lifelines_left -= 1
                    if lifelines_left < 0:
                        log("loop", "❌ No more lifelines in this step")
                        break
                    continue
        
        # If we reach here, we've exhausted all steps
        log("loop", "⚠️ Max steps reached without finding final answer.")
        self.context.final_answer = "FINAL_ANSWER: [Max steps reached]"
        return {"status": "done", "result": self.context.final_answer}
'''

def main():
    print("=" * 70)
    print("🔧 AUTO-FIX: Agent Loop Max Steps Issue")
    print("=" * 70)
    print()
    
    # Check if we're in the right directory
    loop_path = Path("core/loop.py")
    if not loop_path.exists():
        print("❌ ERROR: Cannot find core/loop.py")
        print("   Make sure you run this script from your project root directory")
        print("   where core/ folder exists")
        sys.exit(1)
    
    # Backup the old file
    backup_path = Path("core/loop.py.backup")
    print(f"📦 Backing up old loop.py to {backup_path}...")
    
    try:
        with open(loop_path, 'r') as f:
            old_content = f.read()
        with open(backup_path, 'w') as f:
            f.write(old_content)
        print(f"✅ Backup created: {backup_path}")
    except Exception as e:
        print(f"❌ Failed to create backup: {e}")
        sys.exit(1)
    
    # Write the fixed version
    print(f"\n📝 Writing fixed version to {loop_path}...")
    
    try:
        with open(loop_path, 'w') as f:
            f.write(FIXED_LOOP_CODE)
        print(f"✅ Fixed version written")
    except Exception as e:
        print(f"❌ Failed to write fixed version: {e}")
        print(f"   Restoring backup...")
        with open(loop_path, 'w') as f:
            f.write(old_content)
        sys.exit(1)
    
    # Verify the fix
    print(f"\n🔍 Verifying fix...")
    
    with open(loop_path, 'r') as f:
        new_content = f.read()
    
    checks = [
        ("BREAKING to next step" in new_content, "✅ New code present"),
        ("processing_further = False" not in new_content, "✅ Old bug removed"),
        ("continue  # ← STAYS IN SAME STEP" not in new_content, "✅ Old continue removed"),
        ("while lifelines_left >= 0:" in new_content, "✅ New loop structure"),
    ]
    
    all_passed = True
    for check, message in checks:
        if check:
            print(f"   {message}")
        else:
            print(f"   ❌ {message} - FAILED")
            all_passed = False
    
    if not all_passed:
        print("\n❌ Verification failed! Restoring backup...")
        with open(loop_path, 'w') as f:
            f.write(old_content)
        sys.exit(1)
    
    print(f"\n{'='*70}")
    print(f"✅ SUCCESS! loop.py has been fixed")
    print(f"{'='*70}")
    print()
    print("📋 Next steps:")
    print("   1. Restart your Python environment/IDE")
    print("   2. Clear Python cache: find . -type d -name __pycache__ -exec rm -rf {{}} +")
    print("   3. Run: python agent.py")
    print("   4. Enter your query when prompted")
    print()
    print("📌 Your old file is backed up at: core/loop.py.backup")
    print()

if __name__ == "__main__":
    main()
