# modules/loop.py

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
        step = 0  # Manual step counter

        while step < max_steps or processing_further:
            # Only print step start if we're not continuing from FURTHER_PROCESSING_REQUIRED
            if not processing_further or step == 0 or getattr(self.context, 'step', None) != step:
                print(f"🔁 Step {step+1}/{max_steps} starting...")
            self.context.step = step
            lifelines_left = self.context.agent_profile.strategy.max_lifelines_per_step
            # Only reset processing_further at the start of a truly new step
            # (not when continuing from FURTHER_PROCESSING_REQUIRED in previous iteration)
            if not processing_further:
                # Starting fresh step
                pass
            # else: continuing from FURTHER_PROCESSING_REQUIRED, keep flag True

            # Keep processing in this step if we're in FURTHER_PROCESSING mode or have lifelines
            # The loop continues as long as we have lifelines OR are processing further
            while lifelines_left >= 0 or processing_further:
                # Debug log to track loop state
                log("loop", f"🔄 While loop iteration: step={step+1}, lifelines_left={lifelines_left}, processing_further={processing_further}")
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
                            processing_further = False  # Reset flag on success
                            self.context.final_answer = result
                            self.context.update_subtask_status("solve_sandbox", "success")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox"],
                            )
                            return {"status": "done", "result": self.context.final_answer}
                        elif result.startswith("FURTHER_PROCESSING_REQUIRED:"):
                            content = result.split("FURTHER_PROCESSING_REQUIRED:")[1].strip()
                            self.context.user_input_override  = (
                                f"Original user task: {self.context.user_input}\n\n"
                                f"Your last tool produced this result:\n\n"
                                f"{content}\n\n"
                                f"If this fully answers the task, return:\n"
                                f"FINAL_ANSWER: your answer\n\n"
                                f"Otherwise, return the next FUNCTION_CALL."
                            )
                            log("loop", f"📨 Forwarding intermediate result to continue processing:\n{self.context.user_input_override}\n\n")
                            log("loop", f"🔁 Continuing based on FURTHER_PROCESSING_REQUIRED — Step {step+1} continues within same step...")
                            # Continue in same step (don't break) - this will use user_input_override in next iteration
                            # Set flag to indicate we're in FURTHER_PROCESSING mode
                            processing_further = True
                            # Reset lifelines_left to max since this is continuation, not failure - we want full attempts
                            lifelines_left = self.context.agent_profile.strategy.max_lifelines_per_step
                            log("loop", f"✅ Reset lifelines to {lifelines_left} for continued processing, processing_further={processing_further}")
                            success = True  # Mark as success to avoid decrementing lifelines
                            self.context.update_subtask_status("solve_sandbox", "pending")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,  # Not a failure, just needs more processing
                                tags=["sandbox", "further_processing"],
                            )
                            # IMPORTANT: continue keeps us in the while loop, not the for loop
                            # This ensures we stay in the same step and use user_input_override
                            continue  # Continue in same step with user_input_override
                        elif result.startswith("[sandbox error:"):
                            success = False
                            self.context.final_answer = "FINAL_ANSWER: [Execution failed]"
                        else:
                            success = True
                            self.context.final_answer = f"FINAL_ANSWER: {result}"
                    else:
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

                    if success and "FURTHER_PROCESSING_REQUIRED:" not in result:
                        return {"status": "done", "result": self.context.final_answer}
                    else:
                        lifelines_left -= 1
                        log("loop", f"🛠 Retrying... Lifelines left: {lifelines_left}")
                        continue
                else:
                    log("loop", f"⚠️ Invalid plan detected — retrying... Lifelines left: {lifelines_left-1}")
                    lifelines_left -= 1
                    continue
            
            # If we exit the while loop and we're not in FURTHER_PROCESSING mode, move to next step
            # But if we ARE in FURTHER_PROCESSING mode, we should NOT advance (but the while loop should continue)
            # So we should only increment step if we're not processing further
            if not processing_further:
                step += 1

        log("loop", "⚠️ Max steps reached without finding final answer.")
        self.context.final_answer = "FINAL_ANSWER: [Max steps reached]"
        return {"status": "done", "result": self.context.final_answer}
