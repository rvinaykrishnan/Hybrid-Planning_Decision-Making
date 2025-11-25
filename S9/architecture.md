# Architecture Documentation: Cortex-R Agent System

## Overview

Cortex-R is a reasoning-driven AI agent system designed to solve complex tasks through hybrid planning and decision-making. It combines **Perception**, **Decision/Planning**, and **Action** phases in a continuous loop, leveraging multiple Model Context Protocol (MCP) servers to access diverse tools and capabilities.

The system follows a modular architecture that enables:
- **Intelligent tool selection** through perception-based server routing
- **Adaptive planning** with conservative and exploratory modes
- **Dynamic execution** via sandboxed Python code generation
- **Persistent memory** for session-based context retention
- **Multi-server integration** through MCP protocol

---

## High-Level Architecture

The system is organized into three main layers:

```
┌─────────────────────────────────────────────────────────────┐
│                    APPLICATION LAYER                        │
│                   (agent.py - Entry Point)                  │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                      CORE LAYER                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│  │   Context    │  │     Loop     │  │   Strategy   │    │
│  │              │  │              │  │              │    │
│  │   Session    │  │  Perception  │  │   Planning   │    │
│  │              │  │  Decision    │  │   Selection  │    │
│  │   Memory     │  │   Action     │  │              │    │
│  └──────────────┘  └──────────────┘  └──────────────┘    │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    MODULE LAYER                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│  │  Perception  │  │   Decision   │  │    Action    │    │
│  │              │  │              │  │              │    │
│  │  Memory      │  │ Model Manager│  │    Tools     │    │
│  └──────────────┘  └──────────────┘  └──────────────┘    │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    EXTERNAL LAYER                           │
│              ┌──────────────────────────┐                   │
│              │   MCP Servers (Multi)    │                   │
│              │  ┌────┐  ┌────┐  ┌────┐ │                   │
│              │  │Math│  │Docs│  │Web │ │                   │
│              │  └────┘  └────┘  └────┘ │                   │
│              └──────────────────────────┘                   │
│              ┌──────────────────────────┐                   │
│              │    LLM Services          │                   │
│              │  (Gemini/Ollama)         │                   │
│              └──────────────────────────┘                   │
└─────────────────────────────────────────────────────────────┘
```

---

## Detailed Component Architecture

### 1. Application Layer

#### `agent.py` - Main Entry Point
- **Purpose**: Orchestrates the overall agent lifecycle
- **Responsibilities**:
  - Initialize MCP servers from configuration
  - Manage user interaction loop
  - Handle session lifecycle
  - Process user input and route to AgentLoop
  - Handle FINAL_ANSWER and FURTHER_PROCESSING_REQUIRED responses

**Key Flow**:
```python
1. Load profiles.yaml → Extract MCP server configs
2. Initialize MultiMCP with server configs
3. Create AgentContext with user_input
4. Create AgentLoop with context
5. Run loop and handle results
```

---

### 2. Core Layer

#### 2.1 `core/context.py` - AgentContext

**Purpose**: Central context management for agent state

**Key Components**:
- **AgentProfile**: Loads configuration from `profiles.yaml`
  - Agent metadata (name, id, description)
  - Strategy configuration
  - Memory configuration
  - LLM configuration
  - Persona settings

- **StrategyProfile** (Pydantic Model):
  - `planning_mode`: `conservative` | `exploratory`
  - `exploration_mode`: `parallel` | `sequential` (for exploratory)
  - `memory_fallback_enabled`: Boolean
  - `max_steps`: Maximum agent iteration steps
  - `max_lifelines_per_step`: Retry attempts per step

- **AgentContext**:
  - `user_input`: Current user query
  - `session_id`: Unique session identifier (date/timestamp/UUID based)
  - `dispatcher`: MultiMCP instance for tool calls
  - `mcp_server_descriptions`: Metadata about available servers
  - `step`: Current execution step number
  - `task_progress`: List tracking tool execution status
  - `final_answer`: Result when task completes
  - `memory`: MemoryManager instance

**Session ID Format**: `{year}/{month:02}/{day:02}/session-{timestamp}-{uuid}`

---

#### 2.2 `core/loop.py` - AgentLoop

**Purpose**: Implements the main Perception-Decision-Action (PDA) loop

**Execution Flow**:

```
For each step (up to max_steps):
  For each lifeline (up to max_lifelines_per_step):
    1. PERCEPTION Phase
       ├─ Run perception module
       ├─ Extract intent, entities, tags
       ├─ Select relevant MCP servers
       └─ Get selected tools
    
    2. DECISION/PLANNING Phase
       ├─ Select prompt path based on strategy
       ├─ Filter tools based on perception hints
       ├─ Generate plan (Python solve() function)
       └─ Validate plan structure
    
    3. ACTION Phase
       ├─ Execute solve() in sandbox
       ├─ Route tool calls through MCP dispatcher
       ├─ Handle results:
       │  ├─ FINAL_ANSWER → Return success
       │  ├─ FURTHER_PROCESSING_REQUIRED → Continue loop
       │  └─ Error → Retry with lifeline
       └─ Update memory with execution results
```

**Key Decision Points**:
- **Plan Validation**: Checks for valid `solve()` function signature
- **Result Processing**: Handles three response types
- **Lifeline Management**: Retries on failures up to limit
- **Memory Logging**: Records all tool calls and outputs

---

#### 2.3 `core/strategy.py` - Strategy Selection

**Purpose**: Selects appropriate decision prompts based on planning strategy

**Functions**:
- `select_decision_prompt_path()`: Maps strategy → prompt file
  - `conservative` → `decision_prompt_conservative.txt`
  - `exploratory` + `parallel` → `decision_prompt_exploratory_parallel.txt`
  - `exploratory` + `sequential` → `decision_prompt_exploratory_sequential.txt`

**Planning Modes**:

1. **Conservative Mode**:
   - Plans one tool call at a time
   - Single-step execution
   - Lower risk, sequential approach

2. **Exploratory Mode**:
   - Can plan multiple tool calls
   - Parallel or sequential exploration
   - Memory fallback on failures
   - Higher risk tolerance

---

#### 2.4 `core/session.py` - MultiMCP Dispatcher

**Purpose**: Manages connections to multiple MCP servers

**Classes**:

1. **MCP**: Single server wrapper (legacy)
   - One-time tool calls via stdio transport
   - Creates new subprocess per call

2. **MultiMCP**: Multi-server coordinator
   - **Initialization**:
     - Scans all configured servers
     - Creates tool-to-server mapping
     - Builds server-to-tools index
   
   - **Tool Mapping**:
     ```
     tool_map: {
       "tool_name": {
         "config": {...server config...},
         "tool": {...tool object...}
       }
     }
     
     server_tools: {
       "server_id": [tool1, tool2, ...]
     }
     ```
   
   - **Operations**:
     - `call_tool()`: Routes to correct server, creates session, executes
     - `get_tools_from_servers()`: Returns tools from selected server IDs
     - `list_all_tools()`: Returns all available tool names

**Server Connection Pattern**:
- Stateless connections (new session per call)
- Stdio transport via subprocess
- Automatic server selection based on tool name

---

### 3. Module Layer

#### 3.1 `modules/perception.py` - Perception Module

**Purpose**: Analyzes user input and selects relevant MCP servers

**Process**:
```
User Input
    ↓
Load perception_prompt.txt
    ↓
Format with:
  - Available MCP servers (descriptions)
  - User input
    ↓
LLM Generation (JSON)
    ↓
Parse PerceptionResult:
  - intent: Task intent description
  - entities: Extracted entities
  - tool_hint: Suggested tool name
  - tags: Categorization tags
  - selected_servers: List of server IDs
```

**PerceptionResult** (Pydantic Model):
- `intent`: String description of user intent
- `entities`: List of extracted entities
- `tool_hint`: Optional suggested tool name
- `tags`: List of categorization tags
- `selected_servers`: List of MCP server IDs to use

**Fallback Behavior**:
- On parsing failure → Selects all servers
- Ensures system always has tools available

---

#### 3.2 `modules/decision.py` - Planning/Decision Module

**Purpose**: Generates executable Python `solve()` function plan

**Process**:
```
PerceptionResult + Memory + Tool Descriptions
    ↓
Load decision prompt (based on strategy)
    ↓
Format prompt with:
  - Tool descriptions
  - User input
  - Memory context (optional)
  - Step number / max steps
    ↓
LLM Generation
    ↓
Extract solve() function
    ↓
Validate function signature
    ↓
Return plan (Python code)
```

**Plan Generation**:
- Loads prompt template from `prompts/` directory
- Formats with available tools and context
- Requests LLM to generate complete `solve()` function
- Validates function structure
- Returns executable Python code

**Plan Format**:
```python
async def solve():
    # Tool calls via mcp.call_tool()
    result1 = await mcp.call_tool("tool_name", {"arg": "value"})
    
    # Process results
    final_result = process(result1)
    
    # Return result
    return "FINAL_ANSWER: " + final_result
    # OR
    return "FURTHER_PROCESSING_REQUIRED: intermediate result"
```

---

#### 3.3 `modules/action.py` - Action/Execution Module

**Purpose**: Safely executes generated `solve()` plans

**Sandbox Architecture**:
```python
1. Create isolated module namespace
2. Inject SandboxMCP wrapper:
   - Wraps real MultiMCP dispatcher
   - Tracks call count (max 5 per plan)
   - Routes to actual MCP servers
3. Preload safe built-ins (json, re)
4. Execute plan code
5. Call solve() function (async or sync)
6. Format and return result
```

**Safety Features**:
- **Isolated execution**: No access to file system or system calls
- **Call limiting**: Maximum 5 tool calls per plan
- **Error handling**: Catches exceptions and returns error string
- **Result formatting**: Normalizes output to string

**SandboxMCP Wrapper**:
```python
class SandboxMCP:
    def __init__(self, dispatcher):
        self.dispatcher = dispatcher  # Real MultiMCP
        self.call_count = 0
    
    async def call_tool(self, tool_name, input_dict):
        self.call_count += 1
        if self.call_count > MAX_TOOL_CALLS_PER_PLAN:
            raise RuntimeError("Max calls exceeded")
        return await self.dispatcher.call_tool(tool_name, input_dict)
```

---

#### 3.4 `modules/memory.py` - Memory Management

**Purpose**: Persistent session memory for context retention

**MemoryItem** (Pydantic Model):
- `timestamp`: Float timestamp
- `type`: `run_metadata` | `tool_call` | `tool_output` | `final_answer`
- `text`: Human-readable description
- `tool_name`: Optional tool identifier
- `tool_args`: Optional tool arguments
- `tool_result`: Optional tool result
- `success`: Optional boolean (for tool outputs)
- `tags`: Optional list of tags
- `metadata`: Optional dictionary for additional data

**MemoryManager**:
- **Storage**: JSON files per session in `memory/{year}/{month}/{day}/session-{id}.json`
- **Operations**:
  - `add()`: Add new memory item
  - `load()`: Load session memory from file
  - `save()`: Persist memory to file
  - `add_tool_call()`: Log tool invocation
  - `add_tool_output()`: Log tool result with success status
  - `add_final_answer()`: Log final answer
  - `get_session_items()`: Retrieve all items for current session
  - `find_recent_successes()`: Find recently successful tools (for fallback)

**Memory Structure**:
```
memory/
  {year}/
    {month}/
      {day}/
        session-{timestamp}-{uuid}.json
```

---

#### 3.5 `modules/model_manager.py` - LLM Interface

**Purpose**: Unified interface for multiple LLM providers

**Supported Providers**:
1. **Google Gemini**:
   - Uses `google.genai` client
   - API key from `GEMINI_API_KEY` environment variable
   - Model specified in `config/models.json`

2. **Ollama** (Local):
   - HTTP POST to local Ollama instance
   - URL configured in `config/models.json`
   - Model name from configuration

**Model Configuration** (`config/models.json`):
```json
{
  "models": {
    "gemini": {
      "type": "gemini",
      "model": "gemini-2.0-flash-exp"
    },
    "ollama": {
      "type": "ollama",
      "url": {"generate": "http://localhost:11434/api/generate"},
      "model": "qwen2.5:32b-instruct-q4_0"
    }
  }
}
```

**Model Selection**: Loaded from `profiles.yaml` → `llm.text_generation`

---

#### 3.6 `modules/tools.py` - Tool Utilities

**Utility Functions**:
- `summarize_tools()`: Converts tool list to prompt-friendly string
- `filter_tools_by_hint()`: Filters tools based on perception hint
- `get_tool_map()`: Creates tool name → tool object mapping
- `extract_json_block()`: Extracts JSON from markdown code blocks
- `load_prompt()`: Loads prompt template from file

---

## Complete System Flow

### End-to-End Execution Flow

```mermaid
graph TB
    Start([User Input]) --> Init[Initialize AgentContext]
    Init --> LoadConfig[Load profiles.yaml]
    LoadConfig --> InitMCP[Initialize MultiMCP Servers]
    InitMCP --> CreateLoop[Create AgentLoop]
    
    CreateLoop --> LoopStart[Start Step Loop]
    LoopStart --> CheckSteps{Steps < Max?}
    CheckSteps -->|No| MaxStepsReached[Return: Max Steps Reached]
    CheckSteps -->|Yes| LifelineStart[Start Lifeline Loop]
    
    LifelineStart --> CheckLifelines{Lifelines >= 0?}
    CheckLifelines -->|No| StepComplete[Step Complete]
    CheckLifelines -->|Yes| Perception[PERCEPTION Phase]
    
    Perception --> PerceptLLM[LLM: Analyze Input]
    PerceptLLM --> PerceptParse[Parse PerceptionResult]
    PerceptParse --> SelectServers[Select MCP Servers]
    SelectServers --> GetTools[Get Tools from Servers]
    
    GetTools --> CheckTools{Tools Available?}
    CheckTools -->|No| LogError[Log: No Tools]
    CheckTools -->|Yes| Decision[DECISION Phase]
    
    Decision --> SelectPrompt[Select Prompt Path]
    SelectPrompt --> FilterTools[Filter Tools by Hint]
    FilterTools --> GeneratePlan[LLM: Generate solve Plan]
    GeneratePlan --> ValidatePlan{Valid solve?}
    
    ValidatePlan -->|No| RetryLifeline[Decrement Lifeline]
    RetryLifeline --> CheckLifelines
    
    ValidatePlan -->|Yes| Action[ACTION Phase]
    Action --> ExecuteSandbox[Execute solve in Sandbox]
    ExecuteSandbox --> RouteTool{Need Tool Call?}
    RouteTool -->|Yes| CallMCP[Call MCP Tool]
    CallMCP --> RouteTool
    RouteTool -->|No| GetResult[Get Execution Result]
    
    GetResult --> CheckResult{Result Type?}
    CheckResult -->|FINAL_ANSWER| Success[Return Success]
    CheckResult -->|FURTHER_PROCESSING| UpdateInput[Update user_input_override]
    UpdateInput --> StepComplete
    CheckResult -->|Error| RetryLifeline
    
    StepComplete --> UpdateMemory[Update Memory]
    UpdateMemory --> LoopStart
    
    Success --> End([Return Result])
    MaxStepsReached --> End
    
    style Perception fill:#e1f5ff
    style Decision fill:#fff4e1
    style Action fill:#e1ffe1
    style Success fill:#d4edda
    style MaxStepsReached fill:#f8d7da
```

---

### Data Flow Diagram

```mermaid
sequenceDiagram
    participant User
    participant Agent as agent.py
    participant Context as AgentContext
    participant Loop as AgentLoop
    participant Percept as Perception
    participant Decision as Decision
    participant Action as Action
    participant MCP as MultiMCP
    participant Memory as MemoryManager
    participant LLM as ModelManager
    participant MCP1 as MCP Server 1
    participant MCP2 as MCP Server 2
    
    User->>Agent: User Input
    Agent->>Context: Create Context(user_input)
    Context->>Memory: Load Session Memory
    Agent->>Loop: Create Loop(context)
    Agent->>Loop: run()
    
    Loop->>Percept: run_perception(context)
    Percept->>LLM: Generate Perception JSON
    LLM-->>Percept: PerceptionResult
    Percept->>MCP: Get Tools from Servers
    MCP-->>Percept: Selected Tools
    Percept-->>Loop: PerceptionResult
    
    Loop->>Decision: generate_plan(...)
    Decision->>Memory: Get Session Items
    Memory-->>Decision: Memory Items
    Decision->>LLM: Generate solve() Function
    LLM-->>Decision: Python Code
    Decision-->>Loop: Plan (solve function)
    
    Loop->>Action: run_python_sandbox(plan)
    Action->>Action: Create Sandbox Environment
    Action->>Action: Execute solve()
    
    alt Tool Call Required
        Action->>MCP: call_tool(name, args)
        MCP->>MCP1: Route to Server
        MCP1-->>MCP: Result
        MCP-->>Action: Tool Result
    end
    
    Action-->>Loop: Execution Result
    Loop->>Memory: Add Tool Output
    Memory->>Memory: Save to File
    
    alt Final Answer
        Loop-->>Agent: FINAL_ANSWER
        Agent-->>User: Display Result
    else Further Processing
        Loop->>Context: Update user_input_override
        Loop->>Loop: Continue Loop
    else Error
        Loop->>Loop: Retry with Lifeline
    end
```

---

## MCP Server Architecture

### Server Structure

Each MCP server is a FastMCP application that exposes tools:

```python
from mcp.server.fastmcp import FastMCP
mcp = FastMCP("ServerName")

@mcp.tool()
def tool_name(input: InputModel) -> OutputModel:
    """Tool description for LLM"""
    # Implementation
    return OutputModel(result=...)
```

### Configured Servers

1. **Math Server** (`mcp_server_1.py`):
   - Math operations: add, subtract, multiply, divide, power, etc.
   - String utilities: strings_to_chars_to_int
   - Special functions: fibonacci_numbers, factorial
   - Image processing: create_thumbnail

2. **Documents Server** (`mcp_server_2.py`):
   - Document search: search_stored_documents
   - PDF extraction: extract_pdf
   - Web conversion: convert_webpage_url_into_markdown

3. **Web Search Server** (`mcp_server_3.py`):
   - Web search: duckduckgo_search_results
   - HTML download: download_raw_html_from_url

### Server Configuration (`profiles.yaml`)

```yaml
mcp_servers:
  - id: math
    script: mcp_server_1.py
    cwd: /path/to/working/dir
    description: "Server description"
    capabilities: ["tool1", "tool2"]
    basic_tools: ["tool1"]
```

---

## Configuration Architecture

### `config/profiles.yaml` - Main Configuration

**Sections**:
1. **agent**: Name, ID, description
2. **strategy**: Planning mode, exploration settings, limits
3. **memory**: Storage configuration, summarization settings
4. **llm**: Model selection (text generation, embeddings)
5. **persona**: Tone, verbosity, behavior tags
6. **mcp_servers**: List of MCP server configurations

### `config/models.json` - Model Definitions

Defines available LLM models with:
- Provider type (gemini, ollama)
- Model identifier
- API endpoints/configuration

---

## Prompt Architecture

### Prompt Templates Location: `prompts/`

1. **perception_prompt.txt**:
   - Analyzes user input
   - Selects relevant servers
   - Extracts intent and entities
   - Returns JSON PerceptionResult

2. **decision_prompt_conservative.txt**:
   - Conservative planning mode
   - Single tool call focus
   - Risk-averse approach

3. **decision_prompt_exploratory_parallel.txt**:
   - Exploratory mode with parallel execution
   - Multiple tool calls
   - Higher exploration

4. **decision_prompt_exploratory_sequential.txt**:
   - Exploratory mode with sequential execution
   - Step-by-step exploration
   - Memory-aware planning

---

## Error Handling and Resilience

### Retry Mechanisms

1. **Lifelines per Step**:
   - Each step can retry up to `max_lifelines_per_step` times
   - Triggered on plan generation failure or execution errors

2. **Memory Fallback**:
   - When tools fail, system can fallback to previously successful tools
   - Enabled via `memory_fallback_enabled` flag

3. **Server Fallback**:
   - If perception fails, all servers are selected
   - Ensures tools are always available

### Error Types

1. **Perception Errors**:
   - JSON parsing failure → Default to all servers
   - LLM generation failure → Default perception

2. **Planning Errors**:
   - Invalid `solve()` function → Retry with lifeline
   - LLM generation failure → Return error string

3. **Execution Errors**:
   - Sandbox errors → Caught and returned as string
   - Tool call failures → Propagate through result
   - Max tool calls exceeded → Runtime error

---

## Memory and State Management

### Session Lifecycle

1. **Session Creation**:
   - Generated on first user input
   - Format: `{year}/{month}/{day}/session-{timestamp}-{uuid}`
   - Persistent across agent runs

2. **Memory Persistence**:
   - All tool calls and results stored in JSON
   - Loaded at context creation
   - Saved after each memory operation

3. **Memory Query**:
   - Used in planning phase for context
   - Filters by session ID
   - Supports success tracking for fallback

---

## Security Considerations

### Sandbox Security

1. **Isolated Execution**:
   - No file system access
   - No network access (except via MCP)
   - Limited built-in imports

2. **Tool Call Limits**:
   - Maximum 5 tool calls per plan
   - Prevents infinite loops
   - Resource usage control

3. **Input Validation**:
   - Tool arguments validated by MCP
   - Pydantic models ensure type safety
   - Server-side validation

---

## Performance Considerations

### Optimization Strategies

1. **Server Selection**:
   - Perception filters relevant servers
   - Reduces tool set for planning
   - Faster LLM generation

2. **Stateless Connections**:
   - MCP servers reconnect per call
   - No persistent connection overhead
   - Clean resource management

3. **Memory Management**:
   - Session-based memory limits scope
   - Efficient JSON storage
   - Lazy loading of memory items

---

## Extension Points

### Adding New Components

1. **New MCP Server**:
   - Create server script (FastMCP)
   - Add to `profiles.yaml` → `mcp_servers`
   - Define tools with Pydantic models

2. **New LLM Provider**:
   - Extend `ModelManager` class
   - Add provider type in `models.json`
   - Implement `_provider_generate()` method

3. **New Planning Strategy**:
   - Create prompt template
   - Add mode to `strategy.py` → `select_decision_prompt_path()`
   - Update `profiles.yaml` with new mode

4. **New Memory Backend**:
   - Implement `MemoryManager` interface
   - Update `AgentContext` initialization
   - Add storage configuration

---

## Summary

The Cortex-R agent system implements a sophisticated three-phase (Perception-Decision-Action) architecture with:

- **Modular Design**: Clear separation between core, modules, and external services
- **Flexible Planning**: Multiple strategies (conservative/exploratory) with configurable modes
- **Tool Integration**: Multi-server MCP support with intelligent routing
- **Persistent Memory**: Session-based context retention
- **Safe Execution**: Sandboxed Python code generation and execution
- **Error Resilience**: Multiple retry mechanisms and fallback strategies

The architecture enables the agent to handle complex, multi-step tasks by dynamically selecting tools, generating executable plans, and adapting based on execution results.

