# modules/action.py

from typing import Dict, Any, Union
from pydantic import BaseModel
import asyncio
import types
import json


# Optional logging fallback
try:
    from agent import log
except ImportError:
    import datetime
    def log(stage: str, msg: str):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"[{now}] [{stage}] {msg}")

class ToolCallResult(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result: Union[str, list, dict]
    raw_response: Any

MAX_TOOL_CALLS_PER_PLAN = 5

async def run_python_sandbox(code: str, dispatcher: Any) -> str:
    print("[action] 🔍 Entered run_python_sandbox()")

    # Create a fresh module scope
    sandbox = types.ModuleType("sandbox")

    try:
        # Patch MCP client with real dispatcher
        class SandboxMCP:
            def __init__(self, dispatcher):
                self.dispatcher = dispatcher
                self.call_count = 0

            async def call_tool(self, tool_name: str, input_dict: dict):
                self.call_count += 1
                if self.call_count > MAX_TOOL_CALLS_PER_PLAN:
                    raise RuntimeError(f"Exceeded max tool calls ({MAX_TOOL_CALLS_PER_PLAN}) in solve() plan.")
                # REAL tool call now
                try:
                    log("sandbox", f"🔧 Calling tool: {tool_name} with args: {input_dict}")
                    result = await self.dispatcher.call_tool(tool_name, input_dict)
                    log("sandbox", f"✅ Tool {tool_name} returned: {type(result)} - {str(result)[:200]}")
                    return result
                except Exception as e:
                    log("sandbox", f"❌ Tool {tool_name} failed: {str(e)}")
                    raise RuntimeError(f"Tool call to '{tool_name}' failed: {str(e)}") from e

        sandbox.mcp = SandboxMCP(dispatcher)

        # Preload safe built-ins into the sandbox
        import json, re, math
        sandbox.__dict__["json"] = json
        sandbox.__dict__["re"] = re
        sandbox.__dict__["math"] = math  # For mathematical operations like log, sqrt, etc.
        
        # Add safe parsing helper function
        def safe_parse_result(result):
            """
            Safely parse MCP tool result to extract the actual content.
            Handles various result formats:
            - MCP CallToolResult with content[0].text (JSON string)
            - Direct string results
            - Empty or malformed results
            """
            try:
                # If result is already a string, return as-is
                if isinstance(result, str):
                    # Try to parse as JSON if it looks like JSON
                    if result.strip().startswith("{") or result.strip().startswith("["):
                        try:
                            parsed = json.loads(result)
                            if isinstance(parsed, dict) and "result" in parsed:
                                return parsed["result"]
                            return parsed
                        except:
                            return result
                    return result
                
                # If result has content attribute (MCP CallToolResult)
                if hasattr(result, 'content') and result.content and len(result.content) > 0:
                    content_text = result.content[0].text
                    
                    # Handle empty content
                    if not content_text or not content_text.strip():
                        log("sandbox", "⚠️ Empty content in result, returning string representation")
                        return str(result)
                    
                    # Try to parse as JSON
                    try:
                        parsed = json.loads(content_text)
                        # Extract "result" field if it exists
                        if isinstance(parsed, dict) and "result" in parsed:
                            return parsed["result"]
                        return parsed
                    except json.JSONDecodeError:
                        # Not JSON, return the text as-is
                        log("sandbox", "⚠️ Result content is not JSON, returning as text")
                        return content_text
                
                # Fallback: return string representation
                log("sandbox", "⚠️ Unexpected result format, returning string representation")
                return str(result)
                
            except Exception as e:
                log("sandbox", f"⚠️ Error parsing result: {e}, returning string representation")
                return str(result)
        
        sandbox.__dict__["safe_parse_result"] = safe_parse_result

        # Execute solve fn dynamically
        log("sandbox", "📝 Executing solve() plan...")
        try:
            exec(compile(code, "<solve_plan>", "exec"), sandbox.__dict__)
        except SyntaxError as e:
            log("sandbox", f"❌ Syntax error in plan: {e}")
            raise ValueError(f"Invalid Python syntax in plan: {e}") from e
        except Exception as e:
            log("sandbox", f"❌ Error compiling plan: {e}")
            raise ValueError(f"Failed to compile plan: {e}") from e

        solve_fn = sandbox.__dict__.get("solve")
        if solve_fn is None:
            raise ValueError("No solve() function found in plan.")

        log("sandbox", "🚀 Calling solve() function...")
        try:
            if asyncio.iscoroutinefunction(solve_fn):
                result = await solve_fn()
            else:
                result = solve_fn()
            log("sandbox", f"✅ solve() returned: {type(result)} - {str(result)[:200]}")
        except Exception as e:
            log("sandbox", f"❌ Error executing solve(): {type(e).__name__}: {str(e)}")
            import traceback
            log("sandbox", f"📚 Traceback:\n{traceback.format_exc()}")
            raise RuntimeError(f"Error executing solve(): {str(e)}") from e

        # Clean result formatting
        if isinstance(result, dict) and "result" in result:
            return f"{result['result']}"
        elif isinstance(result, dict):
            return f"{json.dumps(result)}"
        elif isinstance(result, list):
            return f"{' '.join(str(r) for r in result)}"
        else:
            return f"{result}"






    except Exception as e:
        log("sandbox", f"⚠️ Execution error: {e}")
        return f"[sandbox error: {str(e)}]"
