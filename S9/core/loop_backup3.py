# modules/loop.py - FINAL CORRECTED VERSION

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
        processing_further = False  # Track if we're in FURTHER_PROCESSING mode
        
        for step in range(max_steps):
            print(f"🔁 Step {step+1}/{max_steps} starting...")
            self.context.step = step
            lifelines_left = self.context.agent_profile.strategy.max_lifelines_per_step
            
            # ✅ FIX v3: DO NOT RESET processing_further here
            # The flag should persist across steps to maintain continuation state
            # This was a critical bug causing the agent to lose context
            
            # Keep processing in this step if we're in FURTHER_PROCESSING mode or have lifelines
            while lifelines_left >= 0 or processing_further:
                # === Perception ===
                user_input_override = getattr(self.context, "user_input_override", None)
                perception = await run_perception(context=self.context, user_input=user_input_override or self.context.user_input)
                print(f"[perception] {perception}")
                
                selected_servers = perception.selected_servers
                
                # Fallback: if no servers selected (e.g., after FURTHER_PROCESSING_REQUIRED), use all available servers
                if not selected_servers:
                    log("loop", "⚠️ No servers selected, falling back to all available servers")
                    selected_servers = list(self.mcp.server_tools.keys())
                    log("loop", f"→ Using all servers: {selected_servers}")
                
                selected_tools = self.mcp.get_tools_from_servers(selected_servers)
                
                if not selected_tools:
                    # If we're in FURTHER_PROCESSING mode, don't break - try again with full retry
                    if processing_further:
                        log("loop", "⚠️ No tools selected during FURTHER_PROCESSING — retrying with full lifelines")
                        lifelines_left = self.context.agent_profile.strategy.max_lifelines_per_step
                        continue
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
                if re.search(r"^\s*(async\s+)?def\s+solve\s*\(", plan, re.MULTILINE):
                    print("[loop] Detected solve() plan — running sandboxed...")
                    self.context.log_subtask(tool_name="solve_sandbox", status="pending")
                    result = await run_python_sandbox(plan, dispatcher=self.mcp)
                    
                    success = False
                    if isinstance(result, str):
                        result = result.strip()
                        
                        if result.startswith("FINAL_ANSWER:"):
                            success = True
                            processing_further = False  # Reset flag on final answer
                            self.context.final_answer = result
                            self.context.update_subtask_status("solve_sandbox", "success")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox"],
                            )
                            log("loop", "✅ FINAL_ANSWER obtained - exiting agent loop")
                            return {"status": "done", "result": self.context.final_answer}
                        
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
                            
                            log("loop", f"📨 Intermediate result received")
                            log("loop", f"🔁 Moving to Step {step+2}/{max_steps} for further processing...")
                            
                            # ✅ FIX v3: BREAK not CONTINUE
                            # This allows the outer for loop to increment to next step
                            # while maintaining the processing_further flag and user_input_override
                            
                            processing_further = True  # Flag remains for next step
                            success = True
                            self.context.update_subtask_status("solve_sandbox", "pending")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox", "further_processing"],
                            )
                            
                            # ✅ CRITICAL FIX: Break from inner while loop
                            # This allows the next iteration of the outer for loop (next step)
                            # to begin with the user_input_override still set
                            break
                        
                        elif result.startswith("[sandbox error:"):
                            success = False
                            processing_further = False  # Reset on error
                            log("loop", "❌ Sandbox execution error")
                            self.context.final_answer = "FINAL_ANSWER: [Execution failed]"
                        
                        else:
                            # If result doesn't have expected prefix, treat as final answer
                            success = True
                            processing_further = False
                            self.context.final_answer = f"FINAL_ANSWER: {result}"
                    
                    else:
                        # Non-string result, wrap as final answer
                        success = True
                        processing_further = False
                        self.context.final_answer = f"FINAL_ANSWER: {result}"
                    
                    if success:
                        self.context.update_subtask_status("solve_sandbox", "success")
                    else:
                        self.context.update_subtask_status("solve_sandbox", "failure")
                    
                    self.context.memory.add_tool_output(
                        tool_name="solve_sandbox",
                        tool_args={"plan": plan},
                        tool_result={"result": result},
                        success=success,
                        tags=["sandbox"],
                    )
                    
                    # If success and not FURTHER_PROCESSING, exit
                    if success and "FURTHER_PROCESSING_REQUIRED:" not in result:
                        return {"status": "done", "result": self.context.final_answer}
                    else:
                        # Decrement lifelines for retry
                        lifelines_left -= 1
                        log("loop", f"🛠 Retrying with lifelines: {lifelines_left}")
                        continue
                
                else:
                    # Invalid plan - reset processing_further and retry
                    log("loop", f"⚠️ Invalid plan detected — retrying... Lifelines left: {lifelines_left-1}")
                    processing_further = False
                    lifelines_left -= 1
                    continue
            
            # After while loop ends, check if we should continue
            if not processing_further:
                # No more processing needed, we're done
                log("loop", f"Step {step+1} complete - no further processing needed")
                break
        
        # If we exit the for loop without a final answer
        log("loop", "⚠️ Max steps reached without finding final answer.")
        self.context.final_answer = "FINAL_ANSWER: [Max steps reached]"
        return {"status": "done", "result": self.context.final_answer}
