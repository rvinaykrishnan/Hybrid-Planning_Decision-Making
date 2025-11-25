# core/loop.py - COMPLETELY REWRITTEN FOR CLARITY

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
                log("loop", f"📋 Tools selected from servers {selected_servers}: {[t.name for t in selected_tools]}")
                
                if not selected_tools:
                    log("loop", f"⚠️ No tools selected from servers: {selected_servers}")
                    log("loop", f"📊 Available servers and tools: {[(s, [t.name for t in tools]) for s, tools in self.mcp.server_tools.items()]}")
                    log("loop", "⚠️ Aborting step.")
                    break
                
                # === Planning ===
                tool_descriptions = summarize_tools(selected_tools)
                prompt_path = select_decision_prompt_path(
                    planning_mode=self.context.agent_profile.strategy.planning_mode,
                    exploration_mode=self.context.agent_profile.strategy.exploration_mode,
                )
                
                log("loop", f"📝 Generating plan with {len(selected_tools)} tools available...")
                plan = await generate_plan(
                    user_input=user_input_override or self.context.user_input,
                    perception=perception,
                    memory_items=self.context.memory.get_session_items(),
                    tool_descriptions=tool_descriptions,
                    prompt_path=prompt_path,
                    step_num=step + 1,
                    max_steps=max_steps,
                )
                
                print(f"[plan] {plan}")
                log("loop", f"📏 Generated plan length: {len(plan)} characters")
                
                # === Execution ===
                if re.search(r"^\s*(async\s+)?def\s+solve\s*\(", plan, re.MULTILINE):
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
                                f"Original user task: {self.context.user_input}\n\n"
                                f"Your last tool produced this result:\n\n"
                                f"{content}\n\n"
                                f"If this fully answers the task, return:\n"
                                f"FINAL_ANSWER: your answer\n\n"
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
