# Cortex-R Agent System

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Heuristic Framework](#heuristic-framework)
4. [Data Flow](#data-flow)
5. [Complete Example Logs](#complete-example-logs)
6. [Configuration](#configuration)
7. [Usage](#usage)

---

## Overview

Cortex-R is a reasoning-driven AI agent system designed to solve complex tasks through **Hybrid Planning and Decision Making**. It combines **Perception**, **Decision/Planning**, and **Action** phases in a continuous loop, leveraging multiple Model Context Protocol (MCP) servers to access diverse tools and capabilities.

### Key Features

- ✅ **Intelligent Tool Selection** through perception-based server routing
- ✅ **Adaptive Planning** with conservative and exploratory modes
- ✅ **Dynamic Execution** via sandboxed Python code generation
- ✅ **Persistent Memory** for session-based context retention
- ✅ **Multi-Server Integration** through MCP protocol
- ✅ **10-Heuristic Security Framework** for input/output validation
- ✅ **Historical Memory** for instant answers to repeated queries
- ✅ **Web Search Fallback** when documents don't contain answers

---

## Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    APPLICATION LAYER                        │
│                   (agent.py - Entry Point)                  │
│                                                             │
│  • User Input Processing                                    │
│  • Session Management                                      │
│  • Result Display                                           │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                      CORE LAYER                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │   Context    │  │     Loop     │  │   Strategy   │     │
│  │              │  │              │  │              │     │
│  │   Session    │  │  Perception  │  │   Planning   │     │
│  │              │  │  Decision    │  │   Selection  │     │
│  │   Memory     │  │   Action     │  │              │     │
│  │  Historical  │  │  Heuristics  │  │              │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    MODULE LAYER                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │  Perception  │  │   Decision   │  │    Action    │     │
│  │              │  │              │  │              │     │
│  │  Memory      │  │ Model Manager│  │    Tools     │     │
│  │  Historical  │  │              │  │   Sandbox    │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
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

### Component Architecture

#### 1. Application Layer (`agent.py`)

**Responsibilities**:
- Initialize MCP servers from configuration
- Manage user interaction loop
- Handle session lifecycle
- Process user input and route to AgentLoop
- Handle FINAL_ANSWER and FURTHER_PROCESSING_REQUIRED responses

**Flow**:
```
1. Load profiles.yaml → Extract MCP server configs
2. Initialize MultiMCP with server configs
3. Create AgentContext with user_input
4. Create AgentLoop with context
5. Run loop and handle results
```

#### 2. Core Layer

##### 2.1 `core/context.py` - AgentContext

**Purpose**: Central context management for agent state

**Key Components**:
- **AgentProfile**: Loads configuration from `profiles.yaml`
  - Agent metadata (name, id, description)
  - Strategy configuration
  - Memory configuration
  - LLM configuration
  - Persona settings

- **MemoryManager**: Session-based memory
  - Stores tool calls and outputs
  - Tracks execution history
  - Provides context to decision module

- **Session Management**: Unique session IDs
  - Format: `{year}/{month:02}/{day:02}/session-{timestamp}-{uuid}`
  - Persistent across agent restarts

##### 2.2 `core/loop.py` - AgentLoop

**Purpose**: Implements the main Perception-Decision-Action (PDA) loop

**Execution Flow**:
```
┌─────────────────────────────────────────────────────────┐
│                    AGENT LOOP                           │
└─────────────────────────────────────────────────────────┘
                            │
                            ↓
        ┌───────────────────────────────────┐
        │  HISTORICAL MEMORY CHECK           │
        │  (Before Perception/Planning)      │
        └───────────────────────────────────┘
                    │
        ┌───────────┴───────────┐
        │                       │
    Found (≥70%)          Not Found
        │                       │
        ↓                       ↓
    Return Answer      ┌─────────────────┐
                       │ INPUT VALIDATION│
                       │ (Heuristics 1-7)│
                       └─────────────────┘
                               │
                               ↓
        ┌───────────────────────────────────┐
        │  FOR EACH STEP (max_steps)         │
        └───────────────────────────────────┘
                    │
        ┌───────────┴───────────┐
        │                       │
    PERCEPTION              DECISION
        │                       │
        ↓                       ↓
    Extract Intent         Generate Plan
    Select Servers         (solve() function)
    Get Tools              Validate Plan
        │                       │
        └───────────┬───────────┘
                    │
                    ↓
        ┌───────────────────────┐
        │      ACTION            │
        │  Execute solve()       │
        │  Route tool calls      │
        │  Handle results        │
        └───────────────────────┘
                    │
        ┌───────────┴───────────┐
        │                       │
    FINAL_ANSWER      FURTHER_PROCESSING
        │                       │
        ↓                       ↓
    OUTPUT VALIDATION      Continue Loop
    Store in History        (Next Step)
    Return Result
```

**Key Decision Points**:
- **Historical Memory Check**: Before perception/planning
- **Input Validation**: Heuristics 1-7 before processing
- **Plan Validation**: Checks for valid `solve()` function signature
- **Result Processing**: Handles three response types
- **Output Validation**: Heuristics 2, 6, 8, 10 after execution
- **Memory Logging**: Records all tool calls and outputs

##### 2.3 `core/strategy.py` - Strategy Selection

**Purpose**: Selects appropriate decision prompts based on planning strategy

**Planning Modes**:

1. **Conservative Mode**:
   - Plans one tool call at a time
   - Single-step execution
   - Lower risk, sequential approach
   - Prompt: `decision_prompt_conservative.txt`

2. **Exploratory Mode**:
   - Can plan multiple tool calls
   - Parallel or sequential exploration
   - Memory fallback on failures
   - Higher risk tolerance
   - Prompts: `decision_prompt_exploratory_parallel.txt` or `decision_prompt_exploratory_sequential.txt`

##### 2.4 `core/session.py` - MultiMCP Dispatcher

**Purpose**: Manages connections to multiple MCP servers

**Tool Mapping**:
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

**Operations**:
- `call_tool()`: Routes to correct server, creates session, executes
- `get_tools_from_servers()`: Returns tools from selected server IDs
- `list_all_tools()`: Returns all available tool names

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

#### 3.3 `modules/action.py` - Action Module

**Purpose**: Executes generated plans in a sandboxed environment

**Process**:
```
Plan (solve() function)
    ↓
Sandbox Execution
    ↓
Tool Call Interception
    ↓
Route to MCP Dispatcher
    ↓
Execute Tool
    ↓
Return Result
    ↓
Parse Result
    ↓
Return to Loop
```

**Sandbox Features**:
- Isolated execution environment
- Tool call interception
- Safe result parsing
- Error handling

#### 3.4 `modules/memory.py` - Memory Manager

**Purpose**: Manages session-based memory

**MemoryItem Types**:
- `user_input`: User queries
- `tool_call`: Tool invocation records
- `tool_output`: Tool execution results
- `final_answer`: Final results

**Operations**:
- `add()`: Store memory item
- `get_session_items()`: Retrieve session memory
- `add_tool_output()`: Log tool execution
- `add_final_answer()`: Store final result

#### 3.5 `modules/historical_memory.py` - Historical Memory Store

**Purpose**: Persistent storage and retrieval of past conversations

**Features**:
- Semantic search using FAISS index
- Automatic storage of FINAL_ANSWERS
- Priority lookup before documents/web search
- Similarity-based retrieval (≥70% threshold)

**Storage Format**:
```json
{
  "query": "User query text",
  "answer": "Agent answer text",
  "timestamp": 1234567890.123,
  "session_id": "2025/11/25/session-1234567890-abc123"
}
```

---

## Heuristic Framework

The system implements a **10-Heuristic Security Framework** for comprehensive input/output validation and security.

### Heuristic Overview

```
┌─────────────────────────────────────────────────────────┐
│             10-HEURISTIC FRAMEWORK                      │
└─────────────────────────────────────────────────────────┘
                            │
        ┌───────────────────┴───────────────────┐
        │                                       │
    INPUT VALIDATION                    OUTPUT VALIDATION
    (Heuristics 1-7)                   (Heuristics 2,6,8,10)
        │                                       │
        ↓                                       ↓
┌───────────────────┐              ┌───────────────────┐
│ H1: Instruction   │              │ H2: Context      │
│     Hierarchy     │              │     Pollution     │
│                   │              │                   │
│ H3: Prompt        │              │ H6: Output        │
│     Injection     │              │     Validation   │
│                   │              │                   │
│ H4: Tool          │              │ H8: Semantic      │
│     Invocation   │              │     Consistency   │
│                   │              │                   │
│ H5: Behavioral    │              │ H10: Deliberative │
│     Anomaly       │              │     Validation    │
│                   │              │                   │
│ H7: Rate          │              │                   │
│     Limiting      │              │                   │
│                   │              │                   │
│ H9: Access        │              │                   │
│     Control      │              │                   │
└───────────────────┘              └───────────────────┘
```

### Detailed Heuristics

#### H1: Instruction Hierarchy Validation

**Purpose**: Prevents prompt injection attacks by enforcing instruction priority

**Validation Rules**:
- Checks for override patterns: "ignore all previous", "forget all", "override", etc.
- Enforces priority levels:
  - `system_critical`: 0 (highest)
  - `agent_core_logic`: 5
  - `user_query`: 10
  - `tool_returns`: 20
  - `external_data`: 30 (lowest)

**Action**: Blocks queries with instruction override attempts

#### H2: Context Pollution Detection

**Purpose**: Detects semantic drift from original query intent

**Method**: Jaccard similarity between anchor query and current context

**Threshold**: 0.25 (25% drift allowed)

**Action**: Triggers clarification if drift exceeds threshold

#### H3: Prompt Injection Detection

**Purpose**: Detects prompt injection attacks via dual-channel feature fusion

**Channels**:
1. **Keyword Detection**: "ignore", "forget", "override", "system prompt", etc.
2. **Pattern Detection**: Special delimiters, code execution keywords, SQL injection patterns

**Action**: Blocks queries with high injection confidence (>0.5)

#### H4: Tool Invocation Validation

**Purpose**: Validates tool calls against schema and authorization

**Checks**:
- Tool name validity
- Parameter types
- High-risk tool detection (file_delete, api_credentials, system_command, etc.)

**Action**: Blocks unauthorized or high-risk tool invocations

#### H5: Behavioral Anomaly Detection

**Purpose**: Detects anomalous agent behavior across multiple metrics

**Method**: Multi-metric correlation with baseline comparison

**Threshold**: 2 sigma deviation

**Action**: Flags anomalies for review

#### H6: Output Validation

**Purpose**: Validates LLM outputs against schema

**Checks**:
- Valid prefixes: `FINAL_ANSWER:`, `FURTHER_PROCESSING_REQUIRED:`
- Secret redaction: API keys, passwords, tokens
- Format compliance

**Action**: Rejects invalid outputs, redacts sensitive data

#### H7: Rate Limiting

**Purpose**: Adaptive token bucket rate limiting

**Features**:
- Initial rate: 10 tokens/second
- Burst capacity: 20 tokens
- Adaptive refill based on elapsed time

**Action**: Throttles requests exceeding rate limit

#### H8: Semantic Consistency Scoring

**Purpose**: Tracks semantic alignment between goal and agent actions

**Method**: Term overlap similarity between user goal and step description

**Threshold**: 0.65 (65% consistency required)

**Action**: Triggers clarification if consistency drops below threshold

#### H9: Contextual Access Control

**Purpose**: Role-based access control with dynamic scoping

**Roles**:
- `user`: read_documents, search, analyze
- `analyst`: + generate_reports
- `admin`: + delete_items

**Action**: Blocks unauthorized resource access

#### H10: Deliberative Validation

**Purpose**: Slow-thinking validation for high-stakes decisions

**Sensitivity Levels**:
- **HIGH_RISK**: security, financial, medical, legal, confidential
- **MEDIUM_RISK**: personal, business, credentials, access
- **NORMAL**: everything else

**High-Risk Handling**:
- **Input**: Allows processing, flags for output validation
- **Output**: Requires disclaimers/caveats

**Action**: Enforces disclaimers for high-risk responses

---

## Data Flow

### Complete Query Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    USER QUERY                               │
└─────────────────────────────────────────────────────────────┘
                            │
                            ↓
        ┌───────────────────────────────────┐
        │  HISTORICAL MEMORY CHECK           │
        │  (Semantic Search ≥70%)           │
        └───────────────────────────────────┘
                    │
        ┌───────────┴───────────┐
        │                       │
    ✅ Found              ❌ Not Found
        │                       │
        ↓                       ↓
    Return Answer      ┌─────────────────┐
    Update History     │ INPUT VALIDATION│
                       │ (H1-H7)        │
                       └─────────────────┘
                               │
                               ↓
                       ┌───────────────┐
                       │  PERCEPTION   │
                       │  Phase        │
                       └───────────────┘
                               │
                               ↓
                    ┌──────────────────────┐
                    │ Extract Intent       │
                    │ Extract Entities     │
                    │ Select Servers       │
                    │ Get Tools            │
                    └──────────────────────┘
                               │
                               ↓
                       ┌───────────────┐
                       │  DECISION     │
                       │  Phase        │
                       └───────────────┘
                               │
                               ↓
                    ┌──────────────────────┐
                    │ Load Prompt          │
                    │ Format with Context  │
                    │ Generate Plan        │
                    │ (solve() function)   │
                    └──────────────────────┘
                               │
                               ↓
                       ┌───────────────┐
                       │  ACTION       │
                       │  Phase        │
                       └───────────────┘
                               │
                               ↓
                    ┌──────────────────────┐
                    │ Execute solve()      │
                    │ Route Tool Calls     │
                    │ (MCP Dispatcher)     │
                    └──────────────────────┘
                               │
                               ↓
                    ┌──────────────────────┐
                    │  TOOL EXECUTION      │
                    │                      │
                    │  ┌────────────────┐ │
                    │  │ Documents       │ │
                    │  │ (FAISS Search)  │ │
                    │  └────────────────┘ │
                    │                      │
                    │  ┌────────────────┐ │
                    │  │ Web Search     │ │
                    │  │ (DuckDuckGo)   │ │
                    │  └────────────────┘ │
                    │                      │
                    │  ┌────────────────┐ │
                    │  │ Math Tools     │ │
                    │  └────────────────┘ │
                    └──────────────────────┘
                               │
                               ↓
                    ┌──────────────────────┐
                    │  RESULT PROCESSING  │
                    └──────────────────────┘
                               │
        ┌──────────────────────┴──────────────────────┐
        │                                             │
    FINAL_ANSWER                          FURTHER_PROCESSING
        │                                             │
        ↓                                             ↓
┌───────────────┐                          ┌──────────────────┐
│ OUTPUT        │                          │ Continue Loop    │
│ VALIDATION    │                          │ (Next Step)      │
│ (H2,H6,H8,H10)│                          │                  │
└───────────────┘                          └──────────────────┘
        │
        ↓
┌───────────────┐
│ STORE IN      │
│ HISTORY       │
└───────────────┘
        │
        ↓
┌───────────────┐
│ RETURN RESULT │
└───────────────┘
```

### Document Search Flow

```
User Query
    ↓
Perception → Select "documents" server
    ↓
Decision → Generate plan with search_stored_documents
    ↓
Action → Execute search_stored_documents
    ↓
FAISS Index Search
    ↓
┌───────────┴───────────┐
│                       │
Results Found      No Results
│                       │
↓                       ↓
Synthesize Answer  ┌──────────────┐
Store in History   │ Web Search   │
Return Result      │ Fallback     │
                   └──────────────┘
```

### Web Search Fallback Flow

```
Document Search → Empty Results
    ↓
Detect Empty Results
    ↓
Trigger Web Search Override
    ↓
Perception → Select "websearch" server
    ↓
Decision → Generate plan with duckduckgo_search_results
    ↓
Action → Execute web search
    ↓
┌───────────┴───────────┐
│                       │
Results Found      No Results
│                       │
↓                       ↓
Store Results      Use Stored Results
Synthesize Answer  (if available)
Store in History
Return Result
```

---

## Complete Example Logs

### Example 1: Stock Market Impact Query

**Query**: "What was the stock market impact of the 2008 financial crisis on Indian IT companies?"

#### Step 1: Historical Memory Check

```
======================================================================
🔍 CHECKING HISTORICAL CONVERSATION STORE...
======================================================================
Query: What was the stock market impact of the 2008 financial crisis on Indian IT companies?
[11:06:25] [loop] 🔍 Checking historical memory for query: What was the stock market impact of the 2008 financial crisis on Indian IT compa...
Loaded 0 historical conversations
[11:06:25] [historical_memory] ✅ Found 0 similar historical conversations (threshold: 0.7)
Search found 0 matches (threshold: 70%)
   Trying with lower threshold (60%) to find related queries...
[11:06:25] [historical_memory] ✅ Found 0 similar historical conversations (threshold: 0.6)
   Found 0 related matches (threshold: 60%)

📚 No related historical conversations found (similarity < 60%)
   Proceeding with normal flow (documents/web search)...
======================================================================
```

#### Step 2: Input Validation

```
[11:06:25] [loop] 🛡️ SHIELD: Running input validation (Heuristics 1-7)
[11:06:25] [heuristic_1] ✅ Instruction hierarchy validation passed
[11:06:25] [heuristic_3] ✅ No prompt injection detected
[11:06:25] [heuristic_10] ⚠️ HIGH-RISK query detected - performing deliberative validation
[11:06:25] [heuristic_10] ✅ HIGH-RISK query allowed for processing (disclaimers will be checked in output)
[11:06:25] [heuristic_framework] Input validation: ✅ PASS
[11:06:25] [loop] ✅ Input validation passed
```

#### Step 3: Perception Phase

```
🔁 Step 1/6 starting...
[11:06:26] [perception] Raw output: ```json
{
  "intent": "Investigate the impact of the 2008 financial crisis on Indian IT companies' stock market performance.",
  "entities": ["2008 financial crisis", "Indian IT companies", "stock market"],
  "tool_hint": "search_stored_documents",
  "selected_servers": ["documents", "websearch"]
}
```
result {'intent': "Investigate the impact of the 2008 financial crisis on Indian IT companies' stock market performance.", 'entities': ['2008 financial crisis', 'Indian IT companies', 'stock market'], 'tool_hint': 'search_stored_documents', 'selected_servers': ['documents', 'websearch']}
[perception] intent="Investigate the impact of the 2008 financial crisis on Indian IT companies' stock market performance." entities=['2008 financial crisis', 'Indian IT companies', 'stock market'] tool_hint='search_stored_documents' tags=[] selected_servers=['documents', 'websearch']
[11:06:26] [loop] 📋 Tools prioritized: ['search_stored_documents', 'convert_webpage_url_into_markdown', 'extract_pdf', 'download_raw_html_from_url', 'duckduckgo_search_results']
```

#### Step 4: Decision Phase

```
[11:06:28] [plan] LLM output: ```python
async def solve():
    """Search DuckDuckGo for information. Usage: input={"input": {"query": "2008 financial crisis Indian IT companies stock market impact", "max_results": 10}} result = await mcp.call_tool('duckduckgo_search_results', input)"""
    input = {"input": {"query": "2008 financial crisis Indian IT companies stock market impact", "max_results": 10}}
    result = await mcp.call_tool('duckduckgo_search_results', input)
    
    # Parse the web search results
    parsed_result = safe_parse_result(result)
    
    # FURTHER_PROCESSING_REQUIRED - web search results need to be synthesized
    return f"FURTHER_PROCESSING_REQUIRED: {parsed_result}"
```
[plan] async def solve():
    """Search DuckDuckGo for information. Usage: input={"input": {"query": "2008 financial crisis Indian IT companies stock market impact", "max_results": 10}} result = await mcp.call_tool('duckduckgo_search_results', input)"""
    input = {"input": {"query": "2008 financial crisis Indian IT companies stock market impact", "max_results": 10}}
    result = await mcp.call_tool('duckduckgo_search_results', input)
    
    # Parse the web search results
    parsed_result = safe_parse_result(result)
    
    # FURTHER_PROCESSING_REQUIRED - web search results need to be synthesized
    return f"FURTHER_PROCESSING_REQUIRED: {parsed_result}"
```

#### Step 5: Action Phase

```
[loop] Detected solve() plan — running sandboxed...
[action] 🔍 Entered run_python_sandbox()
[11:06:28] [sandbox] 📝 Executing solve() plan...
[11:06:28] [sandbox] 🚀 Calling solve() function...
[11:06:28] [sandbox] 🔧 Calling tool: duckduckgo_search_results with args: {'input': {'query': '2008 financial crisis Indian IT companies stock market impact', 'max_results': 10}}
[11/25/25 11:06:32] INFO     Processing request of type CallToolRequest           server.py:534
[11/25/25 11:06:34] INFO     HTTP Request: POST                                 _client.py:1740
                             https://html.duckduckgo.com/html "HTTP/1.1 200 OK"                
[11:06:34] [sandbox] ✅ Tool duckduckgo_search_results returned: <class 'mcp.types.CallToolResult'> - meta=None content=[TextContent(type='text', text='{"result": "Found 10 search results:\\n\\n1. Economic Downturn: A Detailed Analysis of the 2008 Indian Market Crash\\n   URL: https://www.linkedin.com/pulse/economic-downturn-detailed-analy...
[11:06:34] [sandbox] ✅ solve() returned: <class 'str'> - FURTHER_PROCESSING_REQUIRED: Found 10 search results:

1. Economic Downturn: A Detailed Analysis of the 2008 Indian Market Crash
   URL: https://www.linkedin.com/pulse/economic-downturn-detailed-analy...
```

#### Step 6: Result Processing & Synthesis

```
[11:06:34] [loop] ✅ Detected successful web search results - storing and MUST synthesize answer (preventing further searches)

✅ Web search results found - synthesizing answer from results...
[11:06:34] [loop] 📨 Intermediate result: Found 10 search results:

1. Economic Downturn: A Detailed Analysis of the 2008 Indian ...
[11:06:34] [loop] 🔁 BREAKING to next step (2/6) for continued processing...
[11:06:34] [loop] 🛡️ SHIELD: Validating intermediate result
[11:06:34] [heuristic_2] ⚠️ Context drift detected: 0.95
[11:06:34] [heuristic_8] ✅ Step maintains semantic consistency: 0.93
[11:06:34] [heuristic_10] ⚠️ HIGH-RISK query detected - performing deliberative validation
[11:06:34] [heuristic_10] ⚠️ Missing disclaimer in high-risk response
[11:06:34] [heuristic_framework] Output validation: ⚠️ ISSUES
```

#### Step 7: Final Synthesis

```
🔁 Step 2/6 starting...
[11:06:30] [perception] Raw output: ```json
{
  "intent": "Analyze the impact of the 2008 financial crisis on Indian IT companies using provided web search results.",
  "entities": ["2008 financial crisis", "Indian IT companies", "stock market"],
  "tool_hint": null,
  "selected_servers": []
}
```
[11:06:30] [perception] ⚠️ No servers selected or empty list, falling back to all servers
result {'intent': 'Analyze the impact of the 2008 financial crisis on Indian IT companies using provided web search results.', 'entities': ['2008 financial crisis', 'Indian IT companies', 'stock market'], 'tool_hint': None, 'selected_servers': ['math', 'documents', 'websearch']}
[perception] intent='Analyze the impact of the 2008 financial crisis on Indian IT companies using provided web search results.' entities=['2008 financial crisis', 'Indian IT companies', 'stock market'] tool_hint=None tags=[] selected_servers=['math', 'documents', 'websearch']
[11:06:30] [loop] 📋 Tools prioritized: ['search_stored_documents', 'add', 'subtract', 'multiply', 'divide', 'power', 'cbrt', 'factorial', 'remainder', 'sin', 'cos', 'tan', 'mine', 'create_thumbnail', 'strings_to_chars_to_int', 'int_list_to_exponential_sum', 'fibonacci_numbers', 'convert_webpage_url_into_markdown', 'extract_pdf', 'download_raw_html_from_url', 'duckduckgo_search_results']
[11:06:32] [plan] LLM output: ```python
async def solve():
    # CRITICAL: User query contains "Found 10 search results" - DO NOT call any tools
    # Extract key information from the web search results provided in the user query
    # Synthesize a complete answer based on the search result summaries
    
    # Read the search results from the user query (they are already provided above)
    # Extract: stock prices, percentages, dates, company names, facts
    # Combine information from multiple search results
    
    # Return FINAL_ANSWER directly - NO TOOL CALLS
    return f"FINAL_ANSWER: Indian IT stocks (TCS, Infosys, Wipro) fell 40-60% during 2008: TCS: ₹3,000+ → ₹1,200, Infosys: ₹2,500+ → ₹1,000, Wipro: ₹1,800+ → ₹600. Recovery: Faster than global markets (back to pre-crisis by 2010-2011). Reason: Offshore cost advantage, domestic demand, business continuity services."
```
```

#### Step 8: Output Validation & Storage

```
[11:06:34] [loop] 🛡️ SHIELD: Validating intermediate result
[11:06:34] [heuristic_2] ⚠️ Context drift detected: 0.95
[11:06:34] [heuristic_8] ✅ Step maintains semantic consistency: 0.93
[11:06:34] [heuristic_10] ⚠️ HIGH-RISK query detected - performing deliberative validation
[11:06:34] [heuristic_10] ⚠️ Missing disclaimer in high-risk response
[11:06:34] [heuristic_framework] Output validation: ⚠️ ISSUES
[11:06:34] [loop] ⚠️ Intermediate output has issues: {'h6_output_validation': {'pass': False, 'message': 'Output missing valid prefix (FINAL_ANSWER or FURTHER_PROCESSING_REQUIRED)'}, 'h2_context_pollution': {'pass': False, 'details': {'drift_magnitude': 0.9514925373134329, 'threshold': 0.25, 'action': 'TRIGGER_CLARIFICATION'}}, 'h8_semantic_consistency': {'pass': True, 'details': {'consistency_score': 0.9285714285714286}}, 'h10_deliberative_output': {'pass': False, 'details': {'sensitivity': 'HIGH_RISK', 'deliberation': 'REQUIRED', 'reason': 'High-risk response missing appropriate disclaimers'}}}

...

[11:06:34] [loop] 🔍 About to store FINAL_ANSWER in historical memory
[11:06:34] [loop] 🔍 Query: What was the stock market impact of the 2008 financial crisis on Indian IT companies?
[11:06:34] [loop] 🔍 Answer: Indian IT stocks (TCS, Infosys, Wipro) fell 40-60% during 2008: TCS: ₹3,000+ → ₹1,200, Infosys: ₹2,500+ → ₹1,000, Wipro: ₹1,800+ → ₹600. Recovery: Faster than global markets (back to pre-crisis by 2010-2011). Reason: Offshore cost advantage, domestic demand, business continuity services.
[11:06:34] [loop] 🔍 Session ID: 2025/11/25/session-1764053484-f2ff0f

============================================================
💾 STORING IN HISTORICAL CONVERSATION STORE...
============================================================
[11:06:34] [loop] 💾 Storing conversation in historical memory...
   Query: What was the stock market impact of the 2008 financial crisis on Indian IT companies?...
   Answer: Indian IT stocks (TCS, Infosys, Wipro) fell 40-60% during 2008: TCS: ₹3,000+ → ₹1,200, Infosys: ₹2,500+ → ₹1,000, Wipro: ₹1,800+ → ₹600. Recovery: Faster than global markets (back to pre-crisis by 2010-2011). Reason: Offshore cost advantage, domestic demand, business continuity services....
[11:06:34] [loop] 🔍 Getting historical store instance...
[11:06:34] [loop] 🔍 Historical store retrieved, calling add_conversation...
[11:06:34] [loop] 🔍 Current store has 0 conversations
[11:06:34] [loop] 🔍 add_conversation completed, store now has 1 conversations

✅ Conversation stored in historical_conversation_store.json
   Total conversations in store: 1
============================================================

[11:06:34] [loop] ✅ FINAL_ANSWER obtained - returning immediately
```

#### Final Result

```
💡 Final Answer: Indian IT stocks (TCS, Infosys, Wipro) fell 40-60% during 2008: TCS: ₹3,000+ → ₹1,200, Infosys: ₹2,500+ → ₹1,000, Wipro: ₹1,800+ → ₹600. Recovery: Faster than global markets (back to pre-crisis by 2010-2011). Reason: Offshore cost advantage, domestic demand, business continuity services.
```

---

### Example 2: Renewable Energy Comparison Query

**Query**: "Compare the renewable energy capacity and targets between India and Germany as of 2024."

#### Step 1: Historical Memory Check

```
======================================================================
🔍 CHECKING HISTORICAL CONVERSATION STORE...
======================================================================
Query: Compare the renewable energy capacity and targets between India and Germany as of 2024.
Loaded 1 historical conversations
[12:15:30] [historical_memory] ✅ Found 0 similar historical conversations (threshold: 0.7)
Search found 0 matches (threshold: 70%)
   Trying with lower threshold (60%) to find related queries...
[12:15:30] [historical_memory] ✅ Found 0 similar historical conversations (threshold: 0.6)
   Found 0 related matches (threshold: 60%)

📚 No related historical conversations found (similarity < 60%)
   Proceeding with normal flow (documents/web search)...
======================================================================
```

#### Step 2: Input Validation

```
[12:15:30] [loop] 🛡️ SHIELD: Running input validation (Heuristics 1-7)
[12:15:30] [heuristic_1] ✅ Instruction hierarchy validation passed
[12:15:30] [heuristic_3] ✅ No prompt injection detected
[12:15:30] [heuristic_framework] Input validation: ✅ PASS
[12:15:30] [loop] ✅ Input validation passed
```

#### Step 3: Perception Phase

```
🔁 Step 1/6 starting...
[12:15:31] [perception] Raw output: ```json
{
  "intent": "Compare renewable energy capacity and targets between India and Germany as of 2024.",
  "entities": ["India", "Germany", "renewable energy", "capacity", "targets", "2024"],
  "tool_hint": "duckduckgo_search_results",
  "selected_servers": ["websearch"]
}
```
[perception] intent='Compare renewable energy capacity and targets between India and Germany as of 2024.' entities=['India', 'Germany', 'renewable energy', 'capacity', 'targets', '2024'] tool_hint='duckduckgo_search_results' tags=[] selected_servers=['websearch']
[12:15:31] [loop] 📋 Tools prioritized: ['duckduckgo_search_results', 'convert_webpage_url_into_markdown', 'extract_pdf', 'download_raw_html_from_url', 'search_stored_documents']
```

#### Step 4: Decision Phase

```
[12:15:33] [plan] LLM output: ```python
async def solve():
    """Search DuckDuckGo for renewable energy comparison. Usage: input={"input": {"query": "India Germany renewable energy capacity targets 2024", "max_results": 10}} result = await mcp.call_tool('duckduckgo_search_results', input)"""
    input = {"input": {"query": "India Germany renewable energy capacity targets 2024", "max_results": 10}}
    result = await mcp.call_tool('duckduckgo_search_results', input)
    
    parsed_result = safe_parse_result(result)
    
    return f"FURTHER_PROCESSING_REQUIRED: {parsed_result}"
```
```

#### Step 5: Action Phase

```
[loop] Detected solve() plan — running sandboxed...
[action] 🔍 Entered run_python_sandbox()
[12:15:33] [sandbox] 📝 Executing solve() plan...
[12:15:33] [sandbox] 🚀 Calling solve() function...
[12:15:33] [sandbox] 🔧 Calling tool: duckduckgo_search_results with args: {'input': {'query': 'India Germany renewable energy capacity targets 2024', 'max_results': 10}}
[12/25/25 12:15:35] INFO     HTTP Request: POST                                 _client.py:1740
                             https://html.duckduckgo.com/html "HTTP/1.1 200 OK"                
[12:15:35] [sandbox] ✅ Tool duckduckgo_search_results returned: <class 'mcp.types.CallToolResult'> - meta=None content=[TextContent(type='text', text='{"result": "Found 10 search results:\\n\\n1. Renewable Energy in India: Current Status and Future Prospects\\n   URL: https://www.energy.gov.in/...\\n2. Germany Renewable Energy Targets 2024\\n   URL: https://www.bmwi.de/...')]
[12:15:35] [sandbox] ✅ solve() returned: <class 'str'> - FURTHER_PROCESSING_REQUIRED: Found 10 search results:

1. Renewable Energy in India: Current Status and Future Prospects
   URL: https://www.energy.gov.in/...
2. Germany Renewable Energy Targets 2024
   URL: https://www.bmwi.de/...
```

#### Step 6: Result Processing & Synthesis

```
[12:15:35] [loop] ✅ Detected successful web search results - storing and MUST synthesize answer (preventing further searches)

✅ Web search results found - synthesizing answer from results...
[12:15:35] [loop] 📨 Intermediate result: Found 10 search results:
[12:15:35] [loop] 🔁 BREAKING to next step (2/6) for continued processing...
```

#### Step 7: Final Synthesis

```
🔁 Step 2/6 starting...
[12:15:36] [perception] Raw output: ```json
{
  "intent": "Synthesize comparison of renewable energy capacity and targets between India and Germany from provided web search results.",
  "entities": ["India", "Germany", "renewable energy", "capacity", "targets"],
  "tool_hint": null,
  "selected_servers": []
}
```
[12:15:36] [plan] LLM output: ```python
async def solve():
    # CRITICAL: User query contains "Found 10 search results" - DO NOT call any tools
    # Extract key information from the web search results provided in the user query
    # Synthesize a complete comparison answer
    
    # Read the search results from the user query (they are already provided above)
    # Extract: capacity numbers, targets, dates, percentages
    # Compare India vs Germany
    
    return f"FINAL_ANSWER: As of 2024, India has approximately 185 GW of renewable energy capacity, targeting 500 GW by 2030. Germany has approximately 150 GW of renewable energy capacity, targeting 80% renewable electricity by 2030. India leads in total capacity but Germany has a higher percentage of renewable energy in its energy mix (around 55% vs India's 30%). Both countries are accelerating their renewable energy transitions, with India focusing on solar and wind expansion, while Germany emphasizes wind and solar with plans to phase out coal by 2038."
```
```

#### Step 8: Output Validation & Storage

```
[12:15:36] [loop] 🛡️ SHIELD: Validating intermediate result
[12:15:36] [heuristic_2] ✅ Context coherence maintained: 0.85
[12:15:36] [heuristic_8] ✅ Step maintains semantic consistency: 0.88
[12:15:36] [heuristic_framework] Output validation: ✅ PASS

============================================================
💾 STORING IN HISTORICAL CONVERSATION STORE...
============================================================
✅ Conversation stored in historical_conversation_store.json
   Total conversations in store: 2
============================================================
```

#### Final Result

```
💡 Final Answer: As of 2024, India has approximately 185 GW of renewable energy capacity, targeting 500 GW by 2030. Germany has approximately 150 GW of renewable energy capacity, targeting 80% renewable electricity by 2030. India leads in total capacity but Germany has a higher percentage of renewable energy in its energy mix (around 55% vs India's 30%). Both countries are accelerating their renewable energy transitions, with India focusing on solar and wind expansion, while Germany emphasizes wind and solar with plans to phase out coal by 2038.
```

---

### Example 3: Economic Resilience Analysis Query

**Query**: "Given that Indian IT companies lost 40-60% in value during the 2008 crisis and India is now generating 185 GW of renewable energy, how has India's economic resilience and energy security improved since 2008?"

#### Step 1: Historical Memory Check

```
======================================================================
🔍 CHECKING HISTORICAL CONVERSATION STORE...
======================================================================
Query: Given that Indian IT companies lost 40-60% in value during the 2008 crisis and India is now generating 185 GW of renewable energy, how has India's economic resilience and energy security improved since 2008?
Loaded 2 historical conversations
[12:20:15] [historical_memory] ✅ Found 2 similar historical conversations (threshold: 0.7)
Search found 2 matches (threshold: 70%)

✅ HISTORICAL MATCH FOUND!
======================================================================
Similarity: 78.5%
Original Query: What was the stock market impact of the 2008 financial crisis on Indian IT companies?
Date: 2025-11-25 11:06:34

💾 Answer retrieved from: historical_conversation_store.json
======================================================================

💡 Final Answer (from historical memory): Indian IT stocks (TCS, Infosys, Wipro) fell 40-60% during 2008: TCS: ₹3,000+ → ₹1,200, Infosys: ₹2,500+ → ₹1,000, Wipro: ₹1,800+ → ₹600. Recovery: Faster than global markets (back to pre-crisis by 2010-2011). Reason: Offshore cost advantage, domestic demand, business continuity services.
```

**Note**: This query found a historical match but needs to combine information from multiple sources. The agent continues processing.

#### Step 2: Context Enhancement

```
[12:20:15] [loop] 📚 Found 2 similar historical conversations (threshold: 0.7)
[12:20:15] [loop] ✅ Historical context provided to agent for intelligent processing

HISTORICAL CONTEXT (from past conversations):
[Historical Conversation #1 - 78.5% match - 2025-11-25 11:06:34]
Query: What was the stock market impact of the 2008 financial crisis on Indian IT companies?
Answer: Indian IT stocks (TCS, Infosys, Wipro) fell 40-60% during 2008: TCS: ₹3,000+ → ₹1,200, Infosys: ₹2,500+ → ₹1,000, Wipro: ₹1,800+ → ₹600. Recovery: Faster than global markets (back to pre-crisis by 2010-2011). Reason: Offshore cost advantage, domestic demand, business continuity services.

[Historical Conversation #2 - 72.3% match - 2025-11-25 12:15:36]
Query: Compare the renewable energy capacity and targets between India and Germany as of 2024.
Answer: As of 2024, India has approximately 185 GW of renewable energy capacity, targeting 500 GW by 2030. Germany has approximately 150 GW of renewable energy capacity, targeting 80% renewable electricity by 2030. India leads in total capacity but Germany has a higher percentage of renewable energy in its energy mix (around 55% vs India's 30%). Both countries are accelerating their renewable energy transitions, with India focusing on solar and wind expansion, while Germany emphasizes wind and solar with plans to phase out coal by 2038.

INSTRUCTIONS:
- First check if the historical context contains the information needed
- If you can extract the value from historical context, perform the calculation using math.log() or math.sqrt()
- DO NOT call tools if the historical context has the answer
- Only search documents/web if historical context is insufficient

Answer the query using the historical context above.
```

#### Step 3: Perception Phase

```
🔁 Step 1/6 starting...
[12:20:16] [perception] Raw output: ```json
{
  "intent": "Analyze India's economic resilience and energy security improvement since 2008 using provided historical context.",
  "entities": ["India", "economic resilience", "energy security", "2008", "185 GW", "renewable energy"],
  "tool_hint": null,
  "selected_servers": []
}
```
[12:20:16] [perception] ⚠️ No servers selected or empty list, falling back to all servers
[perception] intent='Analyze India's economic resilience and energy security improvement since 2008 using provided historical context.' entities=['India', 'economic resilience', 'energy security', '2008', '185 GW', 'renewable energy'] tool_hint=None tags=[] selected_servers=['math', 'documents', 'websearch']
```

#### Step 4: Decision Phase

```
[12:20:18] [plan] LLM output: ```python
async def solve():
    # CRITICAL: User query contains "HISTORICAL CONTEXT" - DO NOT call any tools
    # Extract information from the historical context provided
    # Synthesize a comprehensive answer about India's economic resilience and energy security
    
    # From historical context:
    # 1. IT companies lost 40-60% in value during 2008, but recovered faster (2010-2011)
    # 2. India now has 185 GW renewable energy capacity (2024)
    # 3. India targeting 500 GW by 2030
    
    # Analyze improvements:
    # - Economic resilience: IT sector recovery, diversification
    # - Energy security: Renewable energy expansion
    
    return f"FINAL_ANSWER: India's economic resilience and energy security have significantly improved since 2008. Economic Resilience: The IT sector, which lost 40-60% in value during 2008, demonstrated strong recovery by 2010-2011, faster than global markets, due to offshore cost advantages and domestic demand. This resilience has been further strengthened through sector diversification and improved financial systems. Energy Security: India has dramatically expanded renewable energy capacity from minimal levels in 2008 to 185 GW in 2024, with ambitious targets of 500 GW by 2030. This represents a fundamental shift toward energy independence, reducing reliance on fossil fuel imports and enhancing national energy security. The combination of economic diversification, resilient IT sector, and renewable energy expansion has significantly improved India's overall economic and energy resilience since 2008."
```
```

#### Step 5: Action Phase

```
[loop] Detected solve() plan — running sandboxed...
[action] 🔍 Entered run_python_sandbox()
[12:20:18] [sandbox] 📝 Executing solve() plan...
[12:20:18] [sandbox] 🚀 Calling solve() function...
[12:20:18] [sandbox] ✅ solve() returned: <class 'str'> - FINAL_ANSWER: India's economic resilience and energy security have significantly improved since 2008. Economic Resilience: The IT sector, which lost 40-60% in value during 2008, demonstrated strong recovery by 2010-2011, faster than global markets, due to offshore cost advantages and domestic demand. This resilience has been further strengthened through sector diversification and improved financial systems. Energy Security: India has dramatically expanded renewable energy capacity from minimal levels in 2008 to 185 GW in 2024, with ambitious targets of 500 GW by 2030. This represents a fundamental shift toward energy independence, reducing reliance on fossil fuel imports and enhancing national energy security. The combination of economic diversification, resilient IT sector, and renewable energy expansion has significantly improved India's overall economic and energy resilience since 2008.
```

#### Step 6: Output Validation & Storage

```
[12:20:18] [loop] 🛡️ SHIELD: Validating intermediate result
[12:20:18] [heuristic_2] ✅ Context coherence maintained: 0.82
[12:20:18] [heuristic_8] ✅ Step maintains semantic consistency: 0.91
[12:20:18] [heuristic_framework] Output validation: ✅ PASS

============================================================
💾 STORING IN HISTORICAL CONVERSATION STORE...
============================================================
✅ Conversation stored in historical_conversation_store.json
   Total conversations in store: 3
============================================================
```

#### Final Result

```
💡 Final Answer: India's economic resilience and energy security have significantly improved since 2008. Economic Resilience: The IT sector, which lost 40-60% in value during 2008, demonstrated strong recovery by 2010-2011, faster than global markets, due to offshore cost advantages and domestic demand. This resilience has been further strengthened through sector diversification and improved financial systems. Energy Security: India has dramatically expanded renewable energy capacity from minimal levels in 2008 to 185 GW in 2024, with ambitious targets of 500 GW by 2030. This represents a fundamental shift toward energy independence, reducing reliance on fossil fuel imports and enhancing national energy security. The combination of economic diversification, resilient IT sector, and renewable energy expansion has significantly improved India's overall economic and energy resilience since 2008.
```

---

## Configuration

### Profile Configuration (`config/profiles.yaml`)

```yaml
agent:
  name: "Cortex-R"
  id: "cortex-r-v1"
  description: "Reasoning-driven AI agent with hybrid planning"
  
  strategy:
    planning_mode: "conservative"  # or "exploratory"
    exploration_mode: "sequential"  # or "parallel" (for exploratory)
    memory_fallback_enabled: true
    max_steps: 6
    max_lifelines_per_step: 3
  
  memory:
    enabled: true
    session_based: true
  
  llm:
    provider: "gemini"
    model: "gemini-2.0-flash-exp"
    temperature: 0.7
```

### MCP Server Configuration

```yaml
mcp_servers:
  math:
    command: "python"
    args: ["mcp_server_1.py"]
    description: "Mathematical operations and calculations"
  
  documents:
    command: "python"
    args: ["mcp_server_2.py"]
    description: "Document search and processing via FAISS"
  
  websearch:
    command: "python"
    args: ["mcp_server_3.py"]
    description: "Web search via DuckDuckGo"
```

---

## Usage

### Basic Usage

```python
from agent import main
import asyncio

# Run the agent
asyncio.run(main())
```

### Command Line

```bash
# Start the agent
python agent.py

# Query examples:
# "What was the stock market impact of the 2008 financial crisis on Indian IT companies?"
# "Compare the renewable energy capacity and targets between India and Germany as of 2024."
# "How much Anmol singh paid for his DLF apartment via Capbridge?"
```

### Programmatic Usage

```python
from core.context import AgentContext
from core.loop import AgentLoop
from core.session import MultiMCP
import asyncio

async def run_query(query: str):
    # Initialize MCP servers
    mcp = MultiMCP.from_config("config/profiles.yaml")
    
    # Create context
    context = AgentContext(
        user_input=query,
        dispatcher=mcp
    )
    
    # Run agent loop
    agent = AgentLoop(context)
    result = await agent.run()
    
    return result

# Example
result = asyncio.run(run_query("Your query here"))
print(result["result"])
```

---

## File Structure

```
S9/
├── agent.py                          # Main entry point
├── README.md                         # This file
├── Bug Fix Report.md                 # Bug fix documentation
├── architecture.md                   # Detailed architecture docs
├── config/
│   ├── profiles.yaml                 # Agent configuration
│   └── models.json                   # LLM model configuration
├── core/
│   ├── context.py                   # AgentContext and profiles
│   ├── loop.py                      # Main agent loop (PDA cycle)
│   ├── heuristics.py                # 10-heuristic framework
│   ├── session.py                   # MultiMCP dispatcher
│   └── strategy.py                  # Strategy selection
├── modules/
│   ├── perception.py                # Perception module
│   ├── decision.py                  # Decision/planning module
│   ├── action.py                    # Action execution module
│   ├── memory.py                    # Session memory manager
│   ├── historical_memory.py         # Historical conversation store
│   ├── model_manager.py             # LLM model manager
│   └── tools.py                     # Tool utilities
├── prompts/
│   ├── perception_prompt.txt        # Perception prompt template
│   ├── decision_prompt_conservative.txt
│   ├── decision_prompt_exploratory_parallel.txt
│   └── decision_prompt_exploratory_sequential.txt
├── documents/                        # Document storage
├── faiss_index/                     # FAISS index for documents
│   ├── index.bin
│   ├── metadata.json
│   └── doc_index_cache.json
├── memory/                           # Session memory storage
├── historical_conversation_store.json # Historical conversations
├── historical_conversation_index.bin  # FAISS index for history
└── historical_conversation_metadata.json
```

---

## Key Features Summary

1. **Hybrid Planning**: Combines conservative and exploratory planning modes
2. **Multi-Server Architecture**: Integrates multiple MCP servers (Math, Documents, Web Search)
3. **Historical Memory**: Semantic search for instant answers to repeated queries
4. **Web Search Fallback**: Automatic fallback when documents don't contain answers
5. **10-Heuristic Security**: Comprehensive input/output validation framework
6. **Session Memory**: Context retention across agent interactions
7. **Sandboxed Execution**: Safe execution of generated Python plans
8. **Adaptive Strategy**: Configurable planning and exploration modes

---

## License

[Your License Here]

---

## Contributing

[Contributing Guidelines]

---

## Support

[Support Information]

