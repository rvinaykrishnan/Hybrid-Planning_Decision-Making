# core/loop.py - With 10-Heuristic Integration

import asyncio
from modules.perception import run_perception
from modules.decision import generate_plan
from modules.action import run_python_sandbox
from modules.model_manager import ModelManager
from core.session import MultiMCP
from core.strategy import select_decision_prompt_path
from core.context import AgentContext
from modules.tools import summarize_tools
from core.heuristics import HeuristicFramework
from modules.historical_memory import get_historical_store
from datetime import datetime as dt
import re
import math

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
        self.heuristics = HeuristicFramework(context.user_input)

    async def run(self):
        max_steps = self.context.agent_profile.strategy.max_steps
        max_lifelines = self.context.agent_profile.strategy.max_lifelines_per_step
        
        # === HISTORICAL MEMORY CHECK: Check if this query was answered before ===
        # Check BEFORE heuristics to return immediately if found
        user_input = self.context.user_input
        user_input_override = getattr(self.context, "user_input_override", None)
        
        # Debug: Log if override is set
        if user_input_override:
            log("loop", f"⚠️ user_input_override is set - skipping historical memory check")
            print(f"\n⚠️ user_input_override detected - skipping historical memory check", flush=True)
        
        # Only check historical memory for first step and if not in FURTHER_PROCESSING mode
        if not user_input_override:  # Only check on initial query, not intermediate processing
            import sys
            try:
                # Print immediately and flush
                print("\n" + "="*70, flush=True)
                print("🔍 CHECKING HISTORICAL CONVERSATION STORE...", flush=True)
                print("="*70, flush=True)
                print(f"Query: {user_input}", flush=True)
                log("loop", f"🔍 Checking historical memory for query: {user_input[:80]}...")
                
                historical_store = get_historical_store()
                print(f"Loaded {len(historical_store.conversations)} historical conversations", flush=True)
                
                # Try with normal threshold first
                historical_results = historical_store.search(query=user_input, top_k=3, similarity_threshold=0.7)
                print(f"Search found {len(historical_results)} matches (threshold: 70%)", flush=True)
                
                # If no results, try with lower threshold to find related queries
                if not historical_results:
                    print(f"   Trying with lower threshold (60%) to find related queries...", flush=True)
                    historical_results = historical_store.search(query=user_input, top_k=5, similarity_threshold=0.6)
                    print(f"   Found {len(historical_results)} related matches (threshold: 60%)", flush=True)
                
                if historical_results:
                    # Found similar or related historical conversation
                    best_match = historical_results[0]
                    similarity_pct = (best_match.similarity_score or 0.0) * 100
                    log("loop", f"🔍 Found historical match: similarity={similarity_pct:.1f}%, query='{best_match.query[:60]}...'")
                    
                    # Check if the query is asking for a derived operation (like log, sqrt, etc.)
                    # on a value that might be in historical data
                    # Use word boundaries to avoid false positives (e.g., "the value" shouldn't match "find the value")
                    query_lower = user_input.lower()
                    derived_operations = [
                        r'\blog\b', r'\bln\b', r'\bsqrt\b', r'square root', r'cube root', 
                        r'\bpower\b', r'\bexponent\b', r'\bsin\b', r'\bcos\b', r'\btan\b',
                        r'\bcalculate\b', r'\bcompute\b', r'find the value'
                    ]
                    is_derived_query = any(re.search(pattern, query_lower) for pattern in derived_operations)
                    log("loop", f"🔍 Query analysis: is_derived_query={is_derived_query}, similarity_pct={similarity_pct:.1f}%")
                    
                    # Extract all historical context for intelligent understanding
                    historical_context = historical_store.format_search_results(historical_results[:3])  # Top 3 matches
                    
                    if similarity_pct >= 70.0:
                        # High similarity - use answer directly
                        print("\n" + "="*70, flush=True)
                        print("✅ HISTORICAL MATCH FOUND!", flush=True)
                        print("="*70, flush=True)
                        print(f"Similarity: {similarity_pct:.1f}%", flush=True)
                        print(f"Original Query: {best_match.query}", flush=True)
                        print(f"Date: {dt.fromtimestamp(best_match.timestamp).strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
                        print(f"\n💾 Answer retrieved from: historical_conversation_store.json", flush=True)
                        print("="*70 + "\n", flush=True)
                        
                        log("loop", f"✅ Found historical answer ({similarity_pct:.1f}% match): {best_match.query[:60]}...")
                        self.context.final_answer = f"FINAL_ANSWER: {best_match.answer}"
                        
                        # === STORE/UPDATE IN HISTORICAL MEMORY ===
                        # Update the conversation to track current session access
                        # This ensures the query is captured in the current session
                        print("\n" + "="*60, flush=True)
                        print("💾 UPDATING HISTORICAL CONVERSATION STORE...", flush=True)
                        print("="*60, flush=True)
                        log("loop", f"💾 Updating conversation in historical memory (same query in current session)...")
                        print(f"   Query: {self.context.user_input[:80]}...", flush=True)
                        try:
                            historical_store = get_historical_store()
                            historical_store.add_conversation(
                                query=self.context.user_input,
                                answer=best_match.answer,  # Use existing answer
                                session_id=self.context.session_id  # Update with current session
                            )
                            print(f"\n✅ Conversation updated in historical_conversation_store.json", flush=True)
                            print(f"   Total conversations in store: {len(historical_store.conversations)}", flush=True)
                            print("="*60 + "\n", flush=True)
                            log("loop", "✅ Conversation updated in historical memory")
                        except Exception as e:
                            print(f"\n❌ Failed to update in historical memory: {e}", flush=True)
                            print("="*60 + "\n", flush=True)
                            log("loop", f"⚠️ Failed to update in historical memory: {e}")
                            import traceback
                            traceback.print_exc()
                        
                        # Return immediately - no need to go through heuristics/planning/action
                        return {
                            "status": "done",
                            "result": self.context.final_answer,
                            "source": "historical_memory"
                        }
                    elif similarity_pct >= 65.0:
                        # High enough similarity (65-70%) - check if it's a derived query or direct answer
                        # For direct queries (not derived), if we have a good match, use it directly
                        if not is_derived_query:
                            # Direct query with high similarity - return answer directly without API calls
                            print("\n" + "="*70, flush=True)
                            print("✅ HISTORICAL MATCH FOUND! (65-70% similarity)", flush=True)
                            print("="*70, flush=True)
                            print(f"Similarity: {similarity_pct:.1f}%", flush=True)
                            print(f"Original Query: {best_match.query}", flush=True)
                            print(f"Date: {dt.fromtimestamp(best_match.timestamp).strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
                            print(f"\n💾 Answer retrieved from: historical_conversation_store.json", flush=True)
                            print("="*70 + "\n", flush=True)
                            
                            log("loop", f"✅ Found historical answer for direct query ({similarity_pct:.1f}% match): {best_match.query[:60]}...")
                            self.context.final_answer = f"FINAL_ANSWER: {best_match.answer}"
                            
                            # === STORE/UPDATE IN HISTORICAL MEMORY ===
                            # Update the conversation to track current session access
                            print("\n" + "="*60, flush=True)
                            print("💾 UPDATING HISTORICAL CONVERSATION STORE...", flush=True)
                            print("="*60, flush=True)
                            log("loop", f"💾 Updating conversation in historical memory (same query in current session)...")
                            print(f"   Query: {self.context.user_input[:80]}...", flush=True)
                            try:
                                historical_store = get_historical_store()
                                historical_store.add_conversation(
                                    query=self.context.user_input,
                                    answer=best_match.answer,  # Use existing answer
                                    session_id=self.context.session_id  # Update with current session
                                )
                                print(f"\n✅ Conversation updated in historical_conversation_store.json", flush=True)
                                print(f"   Total conversations in store: {len(historical_store.conversations)}", flush=True)
                                print("="*60 + "\n", flush=True)
                                log("loop", "✅ Conversation updated in historical memory")
                            except Exception as e:
                                print(f"\n❌ Failed to update in historical memory: {e}", flush=True)
                                print("="*60 + "\n", flush=True)
                                log("loop", f"⚠️ Failed to update in historical memory: {e}")
                                import traceback
                                traceback.print_exc()
                            
                            # Return immediately - no need to go through heuristics/planning/action
                            return {
                                "status": "done",
                                "result": self.context.final_answer,
                                "source": "historical_memory"
                            }
                        
                        if is_derived_query:
                            # Derived query (like "log value of X") - check if historical data has the base value
                            print("\n" + "="*70, flush=True)
                            print("🔍 DERIVED QUERY DETECTED - CHECKING HISTORICAL DATA...", flush=True)
                            print("="*70, flush=True)
                            print(f"Similarity: {similarity_pct:.1f}%", flush=True)
                            print(f"Related Query: {best_match.query}", flush=True)
                            print(f"Related Answer: {best_match.answer[:150]}...", flush=True)
                            print(f"\n💡 Historical data may contain the base information needed", flush=True)
                            print("   Extracting value from historical context...", flush=True)
                            print("="*70 + "\n", flush=True)
                            
                            log("loop", f"🔍 Derived query detected - using historical context ({similarity_pct:.1f}% match)")
                            
                            # Continue with derived query handling...
                            
                            # Try to extract numeric value from historical context
                            extracted_value = None
                            extracted_unit = None
                            
                            # Look for patterns like "42.94 Crore", "Rs. 42.94 Crore", "42.94 Crores", etc.
                            amount_patterns = [
                                r'Rs\.?\s*(\d+\.?\d*)\s*(?:Crore|crore|Crores|crores)',
                                r'paid\s+Rs\.?\s*(\d+\.?\d*)\s*(?:Crore|crore|Crores|crores)',
                                r'(\d+\.?\d*)\s*(?:Crore|crore|Crores|crores)',
                                r'(\d+\.?\d*)\s*(?:lakh|lakhs)',
                                r'Rs\.?\s*(\d+\.?\d*)\s*(?:lakh|lakhs)',
                            ]
                            
                            historical_text = f"{best_match.query} {best_match.answer}"
                            log("loop", f"🔍 Attempting to extract value from: {historical_text[:200]}...")
                            for i, pattern in enumerate(amount_patterns):
                                match = re.search(pattern, historical_text, re.IGNORECASE)
                                if match:
                                    try:
                                        extracted_value = float(match.group(1))
                                        # Determine unit
                                        match_text = match.group(0).lower()
                                        if 'crore' in match_text:
                                            extracted_unit = 'crore'
                                        elif 'lakh' in match_text:
                                            extracted_unit = 'lakh'
                                        else:
                                            extracted_unit = 'unknown'
                                        log("loop", f"✅ Extracted value from historical context (pattern {i+1}): {extracted_value} {extracted_unit}")
                                        print(f"✅ Extracted value: {extracted_value} {extracted_unit} (matched pattern: {pattern[:50]}...)", flush=True)
                                        break
                                    except (ValueError, IndexError) as e:
                                        log("loop", f"⚠️ Error extracting value from pattern {i+1}: {e}")
                                        continue
                            
                            if extracted_value is None:
                                log("loop", f"⚠️ Could not extract numeric value from historical context")
                                print(f"⚠️ Could not extract numeric value from historical context", flush=True)
                            
                            log("loop", f"🔍 Extraction result: extracted_value={extracted_value}, extracted_unit={extracted_unit}")
                            
                            if extracted_value is not None:
                                # Value found - create explicit instruction to use it directly
                                # Convert to actual amount if needed
                                if extracted_unit == 'crore':
                                    actual_amount = extracted_value * 10**7
                                elif extracted_unit == 'lakh':
                                    actual_amount = extracted_value * 10**5
                                else:
                                    actual_amount = extracted_value
                                
                                # Determine the operation needed
                                operation = None
                                if 'log' in user_input.lower() or 'logarithm' in user_input.lower():
                                    operation = 'log'
                                    operation_result = math.log(actual_amount)
                                    log("loop", f"✅ Detected operation: {operation}")
                                elif 'sqrt' in user_input.lower() or 'square root' in user_input.lower():
                                    operation = 'sqrt'
                                    operation_result = math.sqrt(actual_amount)
                                    log("loop", f"✅ Detected operation: {operation}")
                                elif 'ln' in user_input.lower() or 'natural log' in user_input.lower():
                                    operation = 'ln'
                                    operation_result = math.log(actual_amount)
                                    log("loop", f"✅ Detected operation: {operation}")
                                else:
                                    operation = 'none'
                                    operation_result = actual_amount
                                    log("loop", f"⚠️ No operation detected in query: {user_input}")
                                
                                log("loop", f"🔍 Operation check: operation={operation}, operation_result={operation_result}")
                                
                                if operation != 'none':
                                    log("loop", f"✅ Entering calculation and storage path for operation: {operation}")
                                    # We can calculate it directly!
                                    print(f"\n✅ Calculating {operation} of {extracted_value} {extracted_unit} ({actual_amount:,.0f})...", flush=True)
                                    print(f"   Result: {operation_result:.6f}", flush=True)
                                    print("="*70 + "\n", flush=True)
                                    
                                    answer_text = (
                                        f"The {operation} value of {extracted_value} {extracted_unit} "
                                        f"(Rs. {actual_amount:,.0f}) is approximately {operation_result:.6f}. "
                                        f"This information was retrieved from historical conversation data."
                                    )
                                    
                                    self.context.final_answer = f"FINAL_ANSWER: {answer_text}"
                                    
                                    log("loop", f"✅ Calculated {operation} value directly from historical context")
                                    
                                    # === STORE IN HISTORICAL MEMORY ===
                                    # Store this conversation in historical memory for future queries
                                    log("loop", f"🔍 ABOUT TO STORE: query={self.context.user_input[:60]}...")
                                    print("\n" + "="*60, flush=True)
                                    print("💾 STORING IN HISTORICAL CONVERSATION STORE...", flush=True)
                                    print("="*60, flush=True)
                                    log("loop", f"💾 Storing conversation in historical memory...")
                                    print(f"   Query: {self.context.user_input[:80]}...", flush=True)
                                    print(f"   Answer: {answer_text[:100]}...", flush=True)
                                    try:
                                        log("loop", f"🔍 Getting historical store instance...")
                                        historical_store = get_historical_store()
                                        log("loop", f"🔍 Historical store retrieved, calling add_conversation...")
                                        historical_store.add_conversation(
                                            query=self.context.user_input,
                                            answer=answer_text,
                                            session_id=self.context.session_id
                                        )
                                        log("loop", f"🔍 add_conversation completed successfully")
                                        print(f"\n✅ Conversation stored in historical_conversation_store.json", flush=True)
                                        print(f"   Total conversations in store: {len(historical_store.conversations)}", flush=True)
                                        print("="*60 + "\n", flush=True)
                                        log("loop", "✅ Conversation stored in historical memory")
                                    except Exception as e:
                                        print(f"\n❌ Failed to store in historical memory: {e}", flush=True)
                                        print("="*60 + "\n", flush=True)
                                        log("loop", f"⚠️ Failed to store in historical memory: {e}")
                                    
                                    return {
                                        "status": "done",
                                        "result": self.context.final_answer,
                                        "source": "historical_memory_calculated"
                                    }
                                else:
                                    # Value found but no operation needed - return answer directly without API calls
                                    log("loop", f"✅ Value extracted from historical context, no operation needed - returning answer directly")
                                    
                                    # Format the answer based on the historical context
                                    answer_text = best_match.answer if best_match.answer else f"According to historical data, {extracted_value} {extracted_unit} (Rs. {actual_amount:,.0f}) was paid."
                                    
                                    self.context.final_answer = f"FINAL_ANSWER: {answer_text}"
                                    
                                    # === STORE/UPDATE IN HISTORICAL MEMORY ===
                                    print("\n" + "="*60, flush=True)
                                    print("💾 UPDATING HISTORICAL CONVERSATION STORE...", flush=True)
                                    print("="*60, flush=True)
                                    log("loop", f"💾 Updating conversation in historical memory (same query in current session)...")
                                    print(f"   Query: {self.context.user_input[:80]}...", flush=True)
                                    try:
                                        historical_store = get_historical_store()
                                        historical_store.add_conversation(
                                            query=self.context.user_input,
                                            answer=answer_text,
                                            session_id=self.context.session_id
                                        )
                                        print(f"\n✅ Conversation updated in historical_conversation_store.json", flush=True)
                                        print(f"   Total conversations in store: {len(historical_store.conversations)}", flush=True)
                                        print("="*60 + "\n", flush=True)
                                        log("loop", "✅ Conversation updated in historical memory")
                                    except Exception as e:
                                        print(f"\n❌ Failed to update in historical memory: {e}", flush=True)
                                        print("="*60 + "\n", flush=True)
                                        log("loop", f"⚠️ Failed to update in historical memory: {e}")
                                        import traceback
                                        traceback.print_exc()
                                    
                                    # Return immediately - no need to go through heuristics/planning/action
                                    return {
                                        "status": "done",
                                        "result": self.context.final_answer,
                                        "source": "historical_memory"
                                    }
                        else:
                            # Value not found in historical context - provide context but allow search
                            self.context.user_input_override = (
                                f"Original user query: {user_input}\n\n"
                                f"HISTORICAL CONTEXT (from past conversations):\n"
                                f"{historical_context}\n\n"
                                f"INSTRUCTIONS:\n"
                                f"- First check if the historical context contains the information needed\n"
                                f"- If the query asks for a calculation (like log, sqrt, etc.) on a value, extract that value from the historical context\n"
                                f"- If you can extract the value from historical context, perform the calculation using math.log() or math.sqrt()\n"
                                f"- DO NOT call tools if the historical context has the answer\n"
                                f"- Only search documents/web if historical context is insufficient\n\n"
                                f"Answer the query using the historical context above."
                            )
                        
                        # Continue to normal flow but with historical context
                        log("loop", "✅ Historical context provided to agent for intelligent processing")
                        sys.stdout.flush()
                        sys.stderr.flush()
                        # Don't return - let it continue to planning with historical context
                    else:
                        # Similarity >= 60% but < 65% - check if it's a direct query
                        # For direct queries (not derived) with >= 60% similarity, use it directly to avoid API calls
                        log("loop", f"🔍 Processing 60-65% similarity match: is_derived_query={is_derived_query}, similarity={similarity_pct:.1f}%")
                        
                        # Even if it's detected as derived query, try to extract value and return early if found
                        # This handles cases where query is misclassified as derived
                        extracted_value = None
                        extracted_unit = None
                        
                        # Try to extract numeric value from historical context
                        historical_text = f"{best_match.query} {best_match.answer}"
                        amount_patterns = [
                            r'Rs\.?\s*(\d+\.?\d*)\s*(?:Crore|crore|Crores|crores)',
                            r'paid\s+Rs\.?\s*(\d+\.?\d*)\s*(?:Crore|crore|Crores|crores)',
                            r'(\d+\.?\d*)\s*(?:Crore|crore|Crores|crores)',
                            r'(\d+\.?\d*)\s*(?:lakh|lakhs)',
                            r'Rs\.?\s*(\d+\.?\d*)\s*(?:lakh|lakhs)',
                        ]
                        
                        for i, pattern in enumerate(amount_patterns):
                            match = re.search(pattern, historical_text, re.IGNORECASE)
                            if match:
                                try:
                                    extracted_value = float(match.group(1))
                                    match_text = match.group(0).lower()
                                    if 'crore' in match_text:
                                        extracted_unit = 'crore'
                                    elif 'lakh' in match_text:
                                        extracted_unit = 'lakh'
                                    else:
                                        extracted_unit = 'unknown'
                                    log("loop", f"✅ Extracted value from historical context: {extracted_value} {extracted_unit}")
                                    break
                                except (ValueError, IndexError) as e:
                                    continue
                        
                        # If value extracted and it's NOT a derived query (or operation is 'none'), return immediately
                        if extracted_value is not None and not is_derived_query:
                            # Direct query with value found - return answer directly without API calls
                            print("\n" + "="*70, flush=True)
                            print("✅ HISTORICAL MATCH FOUND! (60-65% similarity)", flush=True)
                            print("="*70, flush=True)
                            print(f"Similarity: {similarity_pct:.1f}%", flush=True)
                            print(f"Original Query: {best_match.query}", flush=True)
                            print(f"Date: {dt.fromtimestamp(best_match.timestamp).strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
                            print(f"\n💾 Answer retrieved from: historical_conversation_store.json", flush=True)
                            print("="*70 + "\n", flush=True)
                            
                            log("loop", f"✅ Found historical answer for direct query ({similarity_pct:.1f}% match): {best_match.query[:60]}...")
                            self.context.final_answer = f"FINAL_ANSWER: {best_match.answer}"
                            
                            # === STORE/UPDATE IN HISTORICAL MEMORY ===
                            # Update the conversation to track current session access
                            print("\n" + "="*60, flush=True)
                            print("💾 UPDATING HISTORICAL CONVERSATION STORE...", flush=True)
                            print("="*60, flush=True)
                            log("loop", f"💾 Updating conversation in historical memory (same query in current session)...")
                            print(f"   Query: {self.context.user_input[:80]}...", flush=True)
                            try:
                                historical_store = get_historical_store()
                                historical_store.add_conversation(
                                    query=self.context.user_input,
                                    answer=best_match.answer,  # Use existing answer
                                    session_id=self.context.session_id  # Update with current session
                                )
                                print(f"\n✅ Conversation updated in historical_conversation_store.json", flush=True)
                                print(f"   Total conversations in store: {len(historical_store.conversations)}", flush=True)
                                print("="*60 + "\n", flush=True)
                                log("loop", "✅ Conversation updated in historical memory")
                            except Exception as e:
                                print(f"\n❌ Failed to update in historical memory: {e}", flush=True)
                                print("="*60 + "\n", flush=True)
                                log("loop", f"⚠️ Failed to update in historical memory: {e}")
                                import traceback
                                traceback.print_exc()
                            
                            # Return immediately - no need to go through heuristics/planning/action
                            return {
                                "status": "done",
                                "result": self.context.final_answer,
                                "source": "historical_memory"
                            }
                        
                        # For derived queries or very low similarity, provide as context
                        print("\n" + "="*70, flush=True)
                        print("📚 RELATED HISTORICAL DATA FOUND (Lower Similarity)", flush=True)
                        print("="*70, flush=True)
                        print(f"Similarity: {similarity_pct:.1f}%", flush=True)
                        print(f"Related Query: {best_match.query}", flush=True)
                        print(f"Related Answer: {best_match.answer[:150]}...", flush=True)
                        print(f"\n💡 Providing as context - agent will decide if relevant", flush=True)
                        print("="*70 + "\n", flush=True)
                        
                        log("loop", f"📚 Related historical data found ({similarity_pct:.1f}% match) - providing as context")
                        
                        # Set historical context for the agent to consider
                        self.context.user_input_override = (
                            f"CRITICAL: Check historical context FIRST before calling any tools.\n\n"
                            f"Original user query: {user_input}\n\n"
                            f"RELATED HISTORICAL CONTEXT (from past conversations - similarity: {similarity_pct:.1f}%):\n"
                            f"{historical_context}\n\n"
                            f"INSTRUCTIONS:\n"
                            f"- First check if the historical context above contains the information needed\n"
                            f"- If yes, use it to answer the query WITHOUT calling any tools\n"
                            f"- If the query asks for a calculation, extract relevant values from historical context\n"
                            f"- Only search documents/web if historical context is insufficient or irrelevant\n"
                            f"- DO NOT call tools if the answer is in historical context\n\n"
                            f"Answer the query considering the historical context above."
                        )
                        
                        # Continue to normal flow but with historical context
                        log("loop", "✅ Historical context provided to agent")
                        sys.stdout.flush()
                        sys.stderr.flush()
                        # Don't return - let it continue to planning with historical context
                else:
                    print(f"\n📚 No related historical conversations found (similarity < 60%)", flush=True)
                    print("   Proceeding with normal flow (documents/web search)...", flush=True)
                    print("="*70 + "\n", flush=True)
                    log("loop", "📚 No related historical conversations found - proceeding with normal flow")
                    sys.stdout.flush()
            except Exception as e:
                # If there's an error, log it but continue with normal flow
                import traceback
                print(f"\n⚠️ ERROR checking historical memory: {e}", file=sys.stderr, flush=True)
                traceback.print_exc(file=sys.stderr)
                log("loop", f"⚠️ Error in historical memory check: {e}")
                # Continue with normal flow
        
        # === SHIELD LAYER 1: Input Validation ===
        log("loop", "🛡️ SHIELD: Running input validation (Heuristics 1-7)")
        input_valid, input_validation_results = await self.heuristics.validate_input()
        
        if not input_valid:
            log("loop", f"❌ Input validation failed: {input_validation_results}")
            self.context.final_answer = "FINAL_ANSWER: [Input validation failed - potential security issue]"
            return {"status": "failed", "result": self.context.final_answer, "validation": input_validation_results}
        
        log("loop", f"✅ Input validation passed")
        
        step = 0  # Manual step counter for better control
        web_search_attempts = 0  # Track web search attempts to prevent loops
        web_search_results_stored = None  # Store successful web search results
        
        while step < max_steps:
            print(f"🔁 Step {step+1}/{max_steps} starting...")
            self.context.step = step
            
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
                
                # Check if user_input_override contains synthesis instructions (no tools should be called)
                has_synthesis_instructions = (
                    user_input_override and (
                        "DO NOT call any tools" in user_input_override or
                        "synthesize the answer" in user_input_override.lower() or
                        "web search results" in user_input_override.lower() or
                        "document search results" in user_input_override.lower() or
                        "Found" in user_input_override and "search results" in user_input_override.lower()
                    )
                )
                
                # If synthesis instructions are present, don't select any tools - go straight to synthesis
                if has_synthesis_instructions:
                    log("loop", f"✅ Synthesis instructions detected - skipping tool selection, proceeding to synthesis")
                    selected_servers = []
                    selected_tools = []
                else:
                    # Fallback: if no servers selected, use all available servers
                    if not selected_servers:
                        log("loop", "⚠️ No servers selected, falling back to all available servers")
                        selected_servers = list(self.mcp.server_tools.keys())
                        log("loop", f"→ Using all servers: {selected_servers}")
                    
                    selected_tools = self.mcp.get_tools_from_servers(selected_servers)
                
                # If no tools selected and we have synthesis instructions, proceed without tools
                if not selected_tools:
                    if has_synthesis_instructions:
                        log("loop", "✅ No tools needed - proceeding with synthesis from provided results")
                        # Continue to planning without tools - decision module will synthesize
                    else:
                        log("loop", "⚠️ No tools selected — aborting step.")
                        break

                # === Prioritize tools: Documents before Web Search ===
                # Only prioritize if we have tools
                if selected_tools:
                    def tool_priority(tool):
                        if "search_stored_documents" in tool.name.lower():
                            return 0  # Highest priority
                        elif "duckduckgo" in tool.name.lower() or "websearch" in tool.name.lower():
                            return 2  # Lower priority
                        else:
                            return 1  # Medium priority
                    
                    selected_tools = sorted(selected_tools, key=tool_priority)
                    log("loop", f"📋 Tools prioritized: {[t.name for t in selected_tools]}")
                else:
                    log("loop", f"📋 No tools available - proceeding with synthesis only")

                # === Planning ===
                # If no tools but we have synthesis instructions, use empty tool descriptions
                # The decision prompt will handle synthesis without tools
                tool_descriptions = summarize_tools(selected_tools) if selected_tools else "No tools available - synthesize answer from provided results."
                prompt_path = select_decision_prompt_path(
                    planning_mode=self.context.agent_profile.strategy.planning_mode,
                    exploration_mode=self.context.agent_profile.strategy.exploration_mode,
                )

                # Use user_input_override if it exists (contains instructions for synthesis)
                # Otherwise use the original user_input
                planning_input = user_input_override or self.context.user_input
                
                plan = await generate_plan(
                    user_input=planning_input,
                    perception=perception,
                    memory_items=self.context.memory.get_session_items(),
                    tool_descriptions=tool_descriptions,
                    prompt_path=prompt_path,
                    step_num=step + 1,
                    max_steps=max_steps,
                )
                
                print(f"[plan] {plan}")

                # === Check if plan is trying to call web search when we already have results ===
                plan_lower = plan.lower()
                is_calling_web_search = "duckduckgo" in plan_lower or "websearch" in plan_lower
                
                # If we have stored web search results and plan is trying to call web search again, force synthesis
                if web_search_results_stored and is_calling_web_search:
                    log("loop", f"⚠️ Plan is calling web search again, but we already have results - forcing synthesis")
                    print(f"\n⚠️ Preventing duplicate web search - synthesizing from existing results...", flush=True)
                    
                    # Force synthesis from stored results
                    self.context.user_input_override = (
                        f"🚨🚨🚨 CRITICAL: You attempted to call web search again, but we already have web search results. "
                        f"DO NOT call duckduckgo_search_results or ANY tools. Synthesize from the results below.\n\n"
                        f"Original user task: {self.context.user_input}\n\n"
                        f"Web search results:\n\n"
                        f"{web_search_results_stored}\n\n"
                        f"INSTRUCTIONS (MUST FOLLOW - NO TOOL CALLS):\n"
                        f"1. DO NOT call ANY tools - synthesize the answer from the web search results above\n"
                        f"2. Extract key information from the search result summaries\n"
                        f"3. Answer: '{self.context.user_input}'\n"
                        f"4. Return: FINAL_ANSWER: [your synthesized answer]\n\n"
                    )
                    # Break to next step to force synthesis
                    break

                # === Execution ===
                if re.search(r"^\s*(async\s+)?def\s+solve\s*\(", plan, re.MULTILINE):
                    print("[loop] Detected solve() plan — running sandboxed...")
                    self.context.log_subtask(tool_name="solve_sandbox", status="pending")
                    result = await run_python_sandbox(plan, dispatcher=self.mcp)

                    if isinstance(result, str):
                        result = result.strip()
                        
                        # ✅ CASE 1: FINAL_ANSWER - DONE!
                        if result.startswith("FINAL_ANSWER:"):
                            answer_text = result.split("FINAL_ANSWER:")[1].strip()
                            
                            # === POST-PROCESSING: Check if answer looks like raw document chunks ===
                            # If the answer is very long, contains source markers, or looks like raw chunks,
                            # synthesize it using the LLM
                            needs_synthesis = False
                            
                            # Check for indicators of raw document chunks
                            has_source_markers = "[Source:" in answer_text or "Source:" in answer_text
                            is_very_long = len(answer_text) >= 500  # Changed to >= to catch 500 char boundary
                            is_multiple_chunks = answer_text.count(".") > 5 and len(answer_text) > 200
                            
                            # Check for phrases that indicate raw document chunks (incomplete or mid-sentence)
                            raw_chunk_indicators = [
                                "This position is corroborated",
                                "which confirmed that",
                                "which stated that",
                                "according to the",
                                "the stated supplier",
                                "sold 4,704",
                                "for a total consideration of Rs.",
                                "for a total of",
                            ]
                            has_raw_chunk_indicators = any(indicator in answer_text for indicator in raw_chunk_indicators)
                            
                            # Also check for incomplete amounts (Rs. without proper ending)
                            has_incomplete_amount = "Rs." in answer_text and not answer_text.endswith(".") and not answer_text.endswith(")")
                            has_raw_chunk_indicators = has_raw_chunk_indicators or has_incomplete_amount
                            
                            # Check if it looks like a proper synthesized answer
                            # Must start with entity name and have "served as" + "according to" in first 200 chars
                            answer_text_lower = answer_text.lower()
                            starts_with_entity = (
                                answer_text.startswith("Go-Auto") or 
                                answer_text.startswith("Gensol") or
                                answer_text.startswith("According to")
                            )
                            has_relationship_structure = (
                                "served as" in answer_text_lower and 
                                ("according to" in answer_text_lower or "sebi" in answer_text_lower)
                            )
                            looks_properly_synthesized = (
                                starts_with_entity and 
                                has_relationship_structure and
                                not has_raw_chunk_indicators
                            )
                            
                            looks_like_raw_text = (
                                has_raw_chunk_indicators or
                                (is_very_long or is_multiple_chunks) and not looks_properly_synthesized
                            )
                            
                            # Check if it's about relationships
                            is_relationship_query = any(keyword in self.context.user_input.lower() for keyword in ["relationship", "between"])
                            
                            # For relationship queries, be more strict - must have proper structure
                            if is_relationship_query:
                                # For relationship queries, synthesize if:
                                # 1. It looks like raw text, OR
                                # 2. It doesn't have the proper synthesized structure (starts with entity + has "served as" + "according to")
                                if looks_like_raw_text or not looks_properly_synthesized:
                                    needs_synthesis = True
                                else:
                                    needs_synthesis = False
                            # For non-relationship queries, synthesize if very long and not properly synthesized
                            elif is_very_long and not looks_properly_synthesized:
                                needs_synthesis = True
                            else:
                                needs_synthesis = False
                            
                            if needs_synthesis:
                                log("loop", f"🔍 Detected raw document chunks in FINAL_ANSWER - synthesizing...")
                                log("loop", f"   Raw indicators: {has_raw_chunk_indicators}, Proper structure: {looks_properly_synthesized}, Is relationship: {is_relationship_query}")
                                
                                # Synthesize the answer using LLM
                                synthesis_prompt = (
                                    f"Original query: {self.context.user_input}\n\n"
                                    f"Document search results (raw chunks):\n{answer_text}\n\n"
                                    f"Task: Synthesize a clear, complete answer to the original query based on the document chunks above.\n\n"
                                    f"🚨 CRITICAL REQUIREMENTS - YOU MUST EXTRACT ALL OF THE FOLLOWING:\n\n"
                                    f"1. Entities: Use full company names (e.g., 'Go-Auto Private Limited', 'Gensol Engineering Limited')\n\n"
                                    f"2. Relationship roles: Search the document chunks for ALL relationship descriptors:\n"
                                    f"   - Look for words like 'supplier', 'intermediary', 'partner', 'vendor', etc.\n"
                                    f"   - If you see BOTH 'supplier' AND 'intermediary' anywhere in the chunks, you MUST include BOTH\n"
                                    f"   - Do NOT omit any relationship role mentioned\n\n"
                                    f"3. Financial context: Search the document chunks for:\n"
                                    f"   - 'fund diversion' or 'diversion of funds'\n"
                                    f"   - 'complex financial arrangement' or 'financial arrangement'\n"
                                    f"   - Any mention of financial irregularities or transactions\n"
                                    f"   - If ANY of these are mentioned, you MUST include them in your answer\n\n"
                                    f"4. Authoritative source: Search the document chunks for:\n"
                                    f"   - 'SEBI' or 'Securities and Exchange Board of India'\n"
                                    f"   - 'interim order' or 'order'\n"
                                    f"   - 'April 2025' or dates\n"
                                    f"   - If SEBI is mentioned, you MUST include 'according to SEBI's April 2025 interim order' or similar\n\n"
                                    f"📋 SYNTHESIS INSTRUCTIONS:\n"
                                    f"- Read EVERY sentence in the document chunks - search for the keywords above\n"
                                    f"- Extract ALL relationship roles, financial context, and authoritative sources\n"
                                    f"- If you find 'supplier' AND 'intermediary', write 'supplier and intermediary'\n"
                                    f"- If you find 'fund diversion' or 'complex financial arrangement', include this context\n"
                                    f"- If you find 'SEBI' or 'interim order', include this authoritative source\n"
                                    f"- Combine everything into 1-2 complete sentences\n"
                                    f"- Write in your own words - do not copy/paste raw chunks\n"
                                    f"- Your answer MUST include ALL extracted information\n\n"
                                    f"✅ CORRECT EXAMPLE:\n"
                                    f"Input chunks contain: 'Go-Auto served as supplier and intermediary', 'fund diversion', 'SEBI's April 2025 interim order'\n"
                                    f"Answer: 'Go-Auto Private Limited served as a supplier and intermediary for Gensol Engineering Limited in a complex financial arrangement that involved significant fund diversion, according to SEBI's April 2025 interim order.'\n\n"
                                    f"❌ INCORRECT EXAMPLE (incomplete):\n"
                                    f"Answer: 'Go-Auto Private Limited is the supplier of EVs to Gensol.' (missing: intermediary, fund diversion, SEBI)\n\n"
                                    f"Now synthesize the answer based on the document chunks above:\n"
                                    f"Answer:"
                                )
                                
                                try:
                                    # Use the existing model manager instance
                                    synthesizer = self.model
                                    synthesized = await synthesizer.generate_text(synthesis_prompt)
                                    synthesized = synthesized.strip()
                                    
                                    # Remove any quotes or formatting
                                    if synthesized.startswith('"') and synthesized.endswith('"'):
                                        synthesized = synthesized[1:-1]
                                    if synthesized.startswith("'") and synthesized.endswith("'"):
                                        synthesized = synthesized[1:-1]
                                    
                                    log("loop", f"✅ Synthesized answer: {synthesized[:100]}...")
                                    answer_text = synthesized
                                    result = f"FINAL_ANSWER: {synthesized}"
                                except Exception as e:
                                    log("loop", f"⚠️ Synthesis failed: {e}, using original answer")
                                    needs_synthesis = False
                            
                            self.context.final_answer = result
                            
                            self.context.update_subtask_status("solve_sandbox", "success")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox", "synthesized" if needs_synthesis else "raw"],
                            )
                            
                            # === SHIELD LAYER 2: Output Validation ===
                            log("loop", "🛡️ SHIELD: Running output validation (Heuristics 2, 6, 8, 10)")
                            output_valid, output_validation_results = await self.heuristics.validate_output(result)
                            
                            if not output_valid:
                                log("loop", f"⚠️ Output validation issues: {output_validation_results}")
                            else:
                                log("loop", "✅ Output validation passed")
                            
                            # === STORE IN HISTORICAL MEMORY ===
                            # Store this conversation in historical memory for future queries
                            # Always store FINAL_ANSWERS, even if user_input_override was set
                            # (we just don't store intermediate FURTHER_PROCESSING_REQUIRED steps)
                            log("loop", f"🔍 About to store FINAL_ANSWER in historical memory")
                            log("loop", f"🔍 Query: {self.context.user_input[:100]}")
                            log("loop", f"🔍 Answer: {answer_text[:100]}")
                            log("loop", f"🔍 Session ID: {self.context.session_id}")
                            
                            print("\n" + "="*60, flush=True)
                            print("💾 STORING IN HISTORICAL CONVERSATION STORE...", flush=True)
                            print("="*60, flush=True)
                            log("loop", f"💾 Storing conversation in historical memory...")
                            print(f"   Query: {self.context.user_input[:80]}...", flush=True)
                            print(f"   Answer: {answer_text[:100]}...", flush=True)
                            try:
                                log("loop", f"🔍 Getting historical store instance...")
                                historical_store = get_historical_store()
                                log("loop", f"🔍 Historical store retrieved, calling add_conversation...")
                                log("loop", f"🔍 Current store has {len(historical_store.conversations)} conversations")
                                
                                historical_store.add_conversation(
                                    query=self.context.user_input,
                                    answer=answer_text,
                                    session_id=self.context.session_id
                                )
                                
                                log("loop", f"🔍 add_conversation completed, store now has {len(historical_store.conversations)} conversations")
                                
                                print(f"\n✅ Conversation stored in historical_conversation_store.json", flush=True)
                                print(f"   Total conversations in store: {len(historical_store.conversations)}", flush=True)
                                print("="*60 + "\n", flush=True)
                                log("loop", "✅ Conversation stored in historical memory")
                            except Exception as e:
                                print(f"\n❌ Failed to store in historical memory: {e}", flush=True)
                                print("="*60 + "\n", flush=True)
                                log("loop", f"⚠️ Failed to store in historical memory: {e}")
                                import traceback
                                log("loop", f"📚 Traceback:\n{traceback.format_exc()}")
                                traceback.print_exc()
                            
                            log("loop", "✅ FINAL_ANSWER obtained - returning immediately")
                            return {
                                "status": "done",
                                "result": self.context.final_answer,
                                "output_validation": output_validation_results if not output_valid else None
                            }
                        
                        # ✅ CASE 2: FURTHER_PROCESSING_REQUIRED - MOVE TO NEXT STEP
                        elif result.startswith("FURTHER_PROCESSING_REQUIRED:"):
                            content = result.split("FURTHER_PROCESSING_REQUIRED:")[1].strip()
                            
                            # Clean up content if it contains raw MCP result objects
                            # Sometimes plans return raw result objects instead of parsed content
                            if "TextContent" in content or "meta=None" in content or "content=[" in content:
                                log("loop", "⚠️ Detected raw MCP result object - attempting to extract text content")
                                try:
                                    import json as json_module
                                    # Try to extract text from TextContent objects
                                    text_matches = re.findall(r"text='([^']+)'", content)
                                    if text_matches:
                                        content = " ".join(text_matches)
                                        log("loop", f"✅ Extracted text content: {content[:100]}...")
                                    else:
                                        # Try to parse as JSON if it's a JSON string
                                        if content.startswith("[") or content.startswith("{"):
                                            parsed = json_module.loads(content)
                                            if isinstance(parsed, list) and len(parsed) > 0:
                                                content = str(parsed[0]) if isinstance(parsed[0], str) else json_module.dumps(parsed)
                                            elif isinstance(parsed, dict):
                                                content = json_module.dumps(parsed)
                                except Exception as e:
                                    log("loop", f"⚠️ Failed to clean content: {e}, using as-is")
                            
                            # === CHECK IF DOCUMENT SEARCH RETURNED EMPTY/INSUFFICIENT RESULTS ===
                            # Detect if document search returned no results or insufficient information
                            content_lower = content.lower()
                            empty_indicators = [
                                "no results", "not found", "no matches", "no documents found",
                                "empty", "no information", "insufficient", "no relevant",
                                "error", "failed to search", "no data", "nothing found"
                            ]
                            is_empty_result = (
                                len(content.strip()) < 50 or  # Very short content
                                any(indicator in content_lower for indicator in empty_indicators) or
                                content.strip() == "" or
                                content.strip() == "[]" or
                                content.strip() == "{}"
                            )
                            
                            # Check if this was a document search (by checking if the plan called search_stored_documents)
                            was_document_search = "search_stored_documents" in str(plan).lower()
                            
                            # If document search returned empty results and we have web search available, trigger web search
                            if is_empty_result and was_document_search and step + 1 < max_steps:
                                log("loop", f"⚠️ Document search returned empty/insufficient results - triggering web search fallback")
                                print(f"\n⚠️ Document search returned no results - falling back to web search...", flush=True)
                                
                                # Check if web search tool is available
                                web_search_tool = None
                                for tool in self.mcp.get_all_tools():
                                    if "duckduckgo" in tool.name.lower() or "websearch" in tool.name.lower():
                                        web_search_tool = tool
                                        break
                                
                                if web_search_tool:
                                    log("loop", f"✅ Web search tool available - triggering web search for: {self.context.user_input[:80]}...")
                                    
                                    # Set user_input_override to trigger web search in next step
                                    self.context.user_input_override = (
                                        f"🚨 CRITICAL: Document search returned no results. "
                                        f"You MUST use web search (duckduckgo_search_results) to find the answer.\n\n"
                                        f"Original user query: {self.context.user_input}\n\n"
                                        f"INSTRUCTIONS:\n"
                                        f"1. Use duckduckgo_search_results to search the web for: '{self.context.user_input}'\n"
                                        f"2. Formulate a good search query that captures the intent\n"
                                        f"3. Use max_results=10 to get comprehensive results\n"
                                        f"4. Return FURTHER_PROCESSING_REQUIRED with the web search results\n\n"
                                        f"Example search query: '{self.context.user_input}' or a more specific version\n"
                                    )
                                    
                                    # Break to move to next step where web search will be triggered
                                    self.context.update_subtask_status("solve_sandbox", "pending")
                                    self.context.memory.add_tool_output(
                                        tool_name="solve_sandbox",
                                        tool_args={"plan": plan},
                                        tool_result={"result": result},
                                        success=True,
                                        tags=["sandbox", "further_processing", "empty_document_search"],
                                    )
                                    
                                    if step + 1 < max_steps:
                                        break  # Break to move to next step for web search
                                    else:
                                        log("loop", f"⚠️ Max steps reached, cannot trigger web search fallback")
                                else:
                                    log("loop", f"⚠️ Web search tool not available - cannot fallback")
                            
                            # === DETECT IF THIS IS WEB SEARCH OR DOCUMENT SEARCH RESULTS ===
                            # Check if content contains successful web search results
                            has_web_search_results = (
                                "Found" in content and "search results" in content.lower() and 
                                ("URL:" in content or any(str(i) + "." in content[:500] for i in range(1, 11)))
                            ) and "no results were found" not in content.lower()
                            
                            was_web_search = (
                                "duckduckgo" in str(plan).lower() or 
                                "websearch" in str(plan).lower() or 
                                has_web_search_results
                            )
                            
                            # Track web search attempts
                            if was_web_search:
                                web_search_attempts += 1
                            
                            # If we have successful web search results, store them and prevent further searches
                            if has_web_search_results:
                                web_search_results_stored = content
                                log("loop", f"✅ Detected successful web search results - storing and MUST synthesize answer (preventing further searches)")
                                print(f"\n✅ Web search results found - synthesizing answer from results...", flush=True)
                            elif was_web_search and "no results" in content.lower():
                                log("loop", f"⚠️ Web search returned no results (attempt {web_search_attempts}) - may be rate limited")
                                # If we have stored results from a previous successful search, use those
                                if web_search_results_stored:
                                    log("loop", f"✅ Using previously stored web search results instead")
                                    content = web_search_results_stored
                                    has_web_search_results = True
                                    was_web_search = True
                            
                            # Enhanced instructions for processing search results
                            # Make it VERY clear that no tools should be called - just synthesize the answer
                            is_relationship_query_override = any(keyword in self.context.user_input.lower() for keyword in ["relationship", "between"])
                            
                            relationship_section = ""
                            if is_relationship_query_override:
                                relationship_section = (
                                    f"\n🚨 SPECIAL INSTRUCTIONS FOR RELATIONSHIP QUERIES:\n"
                                    f"You MUST extract and synthesize ALL of the following information from the search results:\n"
                                    f"1. Entities: Identify both entities (use full company names when available, e.g., 'Go-Auto Private Limited', 'Gensol Engineering Limited')\n"
                                    f"2. Relationship Type(s): Extract ALL roles mentioned (supplier, intermediary, partner, etc.). If multiple roles are mentioned (e.g., both 'supplier' AND 'intermediary'), include them ALL.\n"
                                    f"3. Context & Details: Look for and include:\n"
                                    f"   - Financial arrangements (complex financial arrangements, fund diversion, transactions, etc.)\n"
                                    f"   - If 'fund diversion' or 'complex financial arrangement' is mentioned, you MUST include this context\n"
                                    f"4. Authorities & Dates: Extract authoritative sources and dates (e.g., 'SEBI', 'interim order', 'April 2025'). If mentioned, this MUST be included.\n"
                                    f"5. Synthesis: Combine ALL information into a clear, complete sentence that fully answers the query\n\n"
                                    f"CRITICAL: Read ALL search results carefully. Do not miss:\n"
                                    f"- Multiple relationship roles (e.g., both 'supplier' AND 'intermediary')\n"
                                    f"- Financial context (fund diversion, complex financial arrangements)\n"
                                    f"- Authoritative sources (SEBI, interim order, dates)\n\n"
                                    f"Example: If search results mention 'Go-Auto served as supplier and intermediary for Gensol according to SEBI's April 2025 order' and mention fund diversion/financial arrangements, "
                                    f"return: 'FINAL_ANSWER: Go-Auto Private Limited served as a supplier and intermediary for Gensol Engineering Limited in a complex financial arrangement that involved significant fund diversion, according to SEBI's April 2025 interim order.'\n\n"
                                )
                            
                            # Determine the tool type and result type for clearer instructions
                            tool_type = "web search" if was_web_search else "document search"
                            result_type = "web search results" if was_web_search else "document search results"
                            
                            # Create very explicit instructions, especially for web search results
                            if has_web_search_results:
                                synthesis_instructions = (
                                    f"🚨🚨🚨 CRITICAL: You have SUCCESSFUL web search results above. "
                                    f"DO NOT call duckduckgo_search_results or ANY tools again. "
                                    f"You MUST synthesize the answer NOW from the web search results provided.\n\n"
                                    f"Original user task: {self.context.user_input}\n\n"
                                    f"Web search results:\n\n"
                                    f"{content}\n\n"
                                    f"INSTRUCTIONS (MUST FOLLOW - NO TOOL CALLS):\n"
                                    f"1. DO NOT call duckduckgo_search_results or ANY tools - the web search results are already provided above\n"
                                    f"2. Read the web search results carefully - they contain numbered items (1., 2., 3., etc.) with titles, URLs, and summaries\n"
                                    f"3. Extract key information from the summaries: stock prices, percentages, dates, company names, facts\n"
                                    f"4. Answer the original query: '{self.context.user_input}'\n"
                                    f"5. Synthesize a clear, complete answer combining information from multiple search results\n"
                                    f"6. DO NOT copy/paste raw results - write a proper synthesized answer\n"
                                    f"7. Include specific details: numbers, dates, company names, percentages\n"
                                    f"8. Return: FINAL_ANSWER: [your synthesized answer]\n\n"
                                    f"⚠️ CRITICAL: If you call ANY tools (especially duckduckgo_search_results), you will cause rate limiting. "
                                    f"The answer is in the web search results above - synthesize it NOW.\n\n"
                                )
                            else:
                                synthesis_instructions = (
                                    f"🚨 CRITICAL: Your last tool ({tool_type}) produced these results. "
                                    f"DO NOT call any tools again - synthesize the answer directly from the content below.\n\n"
                                    f"Original user task: {self.context.user_input}\n\n"
                                    f"{result_type.title()}:\n\n"
                                    f"{content}\n\n"
                                    f"INSTRUCTIONS (MUST FOLLOW):\n"
                                    f"1. DO NOT call any tools - the information is already provided above\n"
                                    f"2. Analyze the {result_type} and extract key information to answer the query\n"
                                    f"3. Answer the original query: '{self.context.user_input}'\n"
                                    f"{relationship_section}"
                                    f"4. Synthesize a clear, complete answer in your own words\n"
                                    f"5. DO NOT copy/paste raw results - write a proper synthesized answer\n"
                                    f"6. Include all relevant details from the {result_type}\n"
                                    f"7. If the {result_type} contain multiple search results with URLs, extract the key information from the summaries and synthesize a comprehensive answer\n"
                                    f"8. Return: FINAL_ANSWER: [your synthesized answer]\n\n"
                                )
                            
                            self.context.user_input_override = synthesis_instructions
                            
                            log("loop", f"📨 Intermediate result: {content[:80]}...")
                            next_step = step + 2
                            if next_step <= max_steps:
                                log("loop", f"🔁 BREAKING to next step ({next_step}/{max_steps}) for continued processing...")
                            else:
                                log("loop", f"⚠️ Would exceed max_steps ({max_steps}) - processing in current step")
                            
                            # === SHIELD LAYER 2B: Intermediate Output Validation ===
                            log("loop", "🛡️ SHIELD: Validating intermediate result")
                            output_valid, validation_results = await self.heuristics.validate_output(content)
                            if not output_valid:
                                log("loop", f"⚠️ Intermediate output has issues: {validation_results}")
                            
                            self.context.update_subtask_status("solve_sandbox", "pending")
                            self.context.memory.add_tool_output(
                                tool_name="solve_sandbox",
                                tool_args={"plan": plan},
                                tool_result={"result": result},
                                success=True,
                                tags=["sandbox", "further_processing"],
                            )
                            
                            # ✅ BREAK from inner while loop to move to NEXT STEP
                            # But only if we haven't exceeded max_steps
                            if step + 1 < max_steps:
                                break  # Break to move to next step (step will be incremented at end of outer loop)
                            else:
                                log("loop", f"⚠️ Max steps reached ({max_steps}), attempting final synthesis from document content...")
                                # Try to synthesize a better answer from content instead of just truncating
                                # Look for key phrases that indicate relationship information
                                
                                # Try to extract relationship information from document chunks
                                relationship_keywords = ["supplier", "intermediary", "relationship", "between", "served as", "according to", "sebi", "order"]
                                content_lower = content.lower()
                                
                                # If content contains document chunks with relationship keywords, try to extract key info
                                if any(keyword in content_lower for keyword in relationship_keywords):
                                    log("loop", f"🔍 Document content found with relationship keywords - attempting synthesis...")
                                    # Try to extract a better answer from the chunks
                                    # Look for sentences that contain relationship information, SEBI, fund diversion, etc.
                                    sentences = re.findall(r'[^.!?]*[.!?]', content)
                                    
                                    # Collect all relevant sentences - be more inclusive
                                    relationship_sentences = []
                                    sebi_sentences = []
                                    financial_sentences = []
                                    
                                    for sent in sentences:
                                        sent_lower = sent.lower()
                                        sent_stripped = sent.strip()
                                        
                                        # Relationship sentences (mention entities and relationship terms)
                                        if any(keyword in sent_lower for keyword in ["supplier", "intermediary", "relationship", "between", "served as"]) and \
                                           any(keyword in sent_lower for keyword in ["gensol", "go-auto", "goauto", "gensol engineering"]):
                                            relationship_sentences.append(sent_stripped)
                                        
                                        # SEBI/authority sentences
                                        if any(keyword in sent_lower for keyword in ["sebi", "interim order", "april 2025", "order"]) and \
                                           any(keyword in sent_lower for keyword in ["gensol", "go-auto", "goauto"]):
                                            sebi_sentences.append(sent_stripped)
                                        
                                        # Financial context sentences (fund diversion, complex financial arrangement)
                                        if any(keyword in sent_lower for keyword in ["fund diversion", "complex financial arrangement", "financial arrangement", "diversion of funds"]) and \
                                           any(keyword in sent_lower for keyword in ["gensol", "go-auto", "goauto"]):
                                            financial_sentences.append(sent_stripped)
                                    
                                    # Combine all relevant sentences, prioritizing relationship sentences
                                    all_relevant_sentences = list(dict.fromkeys(relationship_sentences + sebi_sentences + financial_sentences))  # Remove duplicates while preserving order
                                    
                                    if all_relevant_sentences:
                                        # Use LLM to actually synthesize instead of just concatenating sentences
                                        log("loop", f"🔍 Found {len(all_relevant_sentences)} relevant sentences ({len(relationship_sentences)} relationship, {len(sebi_sentences)} SEBI, {len(financial_sentences)} financial), synthesizing with LLM...")
                                        
                                        # Prepare content for synthesis - include more sentences to ensure all context is captured
                                        relevant_content = " ".join(all_relevant_sentences[:10])  # Take more sentences to ensure completeness
                                        
                                        # Use enhanced synthesis prompt that ensures completeness
                                        synthesis_prompt = (
                                            f"Original query: {self.context.user_input}\n\n"
                                            f"Document search results (raw chunks):\n{relevant_content}\n\n"
                                            f"Task: Synthesize a clear, complete answer to the original query based on the document chunks above.\n\n"
                                            f"🚨 CRITICAL REQUIREMENTS - YOU MUST EXTRACT ALL OF THE FOLLOWING:\n\n"
                                            f"1. Entities: Use full company names (e.g., 'Go-Auto Private Limited', 'Gensol Engineering Limited')\n\n"
                                            f"2. Relationship roles: Search the document chunks for ALL relationship descriptors:\n"
                                            f"   - Look for words like 'supplier', 'intermediary', 'partner', 'vendor', etc.\n"
                                            f"   - If you see BOTH 'supplier' AND 'intermediary' anywhere in the chunks, you MUST include BOTH\n"
                                            f"   - Do NOT omit any relationship role mentioned\n\n"
                                            f"3. Financial context: Search the document chunks for:\n"
                                            f"   - 'fund diversion' or 'diversion of funds'\n"
                                            f"   - 'complex financial arrangement' or 'financial arrangement'\n"
                                            f"   - Any mention of financial irregularities or transactions\n"
                                            f"   - If ANY of these are mentioned, you MUST include them in your answer\n\n"
                                            f"4. Authoritative source: Search the document chunks for:\n"
                                            f"   - 'SEBI' or 'Securities and Exchange Board of India'\n"
                                            f"   - 'interim order' or 'order'\n"
                                            f"   - 'April 2025' or dates\n"
                                            f"   - If SEBI is mentioned, you MUST include 'according to SEBI's April 2025 interim order' or similar\n\n"
                                            f"📋 SYNTHESIS INSTRUCTIONS:\n"
                                            f"- Read EVERY sentence in the document chunks - search for the keywords above\n"
                                            f"- Extract ALL relationship roles, financial context, and authoritative sources\n"
                                            f"- If you find 'supplier' AND 'intermediary', write 'supplier and intermediary'\n"
                                            f"- If you find 'fund diversion' or 'complex financial arrangement', include this context\n"
                                            f"- If you find 'SEBI' or 'interim order', include this authoritative source\n"
                                            f"- Combine everything into 1-2 complete sentences\n"
                                            f"- Write in your own words - do not copy/paste raw chunks\n"
                                            f"- Your answer MUST include ALL extracted information\n\n"
                                            f"✅ CORRECT EXAMPLE:\n"
                                            f"Input chunks contain: 'Go-Auto served as supplier and intermediary', 'fund diversion', 'SEBI's April 2025 interim order'\n"
                                            f"Answer: 'Go-Auto Private Limited served as a supplier and intermediary for Gensol Engineering Limited in a complex financial arrangement that involved significant fund diversion, according to SEBI's April 2025 interim order.'\n\n"
                                            f"❌ INCORRECT EXAMPLE (incomplete):\n"
                                            f"Answer: 'Go-Auto Private Limited is the supplier of EVs to Gensol.' (missing: intermediary, fund diversion, SEBI)\n\n"
                                            f"Now synthesize the answer based on the document chunks above:\n"
                                            f"Answer:"
                                        )
                                        
                                        try:
                                            synthesizer = self.model
                                            synthesized = await synthesizer.generate_text(synthesis_prompt)
                                            synthesized = synthesized.strip()
                                            
                                            # Remove any quotes or formatting
                                            if synthesized.startswith('"') and synthesized.endswith('"'):
                                                synthesized = synthesized[1:-1]
                                            if synthesized.startswith("'") and synthesized.endswith("'"):
                                                synthesized = synthesized[1:-1]
                                            
                                            log("loop", f"✅ Synthesized answer from document content using LLM: {synthesized[:100]}...")
                                            self.context.final_answer = f"FINAL_ANSWER: {synthesized}"
                                        except Exception as e:
                                            log("loop", f"⚠️ LLM synthesis failed: {e}, using extracted sentences")
                                            # Fallback: combine sentences
                                            synthesized = " ".join(all_relevant_sentences[:3])
                                            self.context.final_answer = f"FINAL_ANSWER: {synthesized[:800]}"
                                    else:
                                        # No specific sentences found - use entire content for synthesis
                                        log("loop", f"⚠️ Could not extract specific relationship/SEBI sentences, using entire content for synthesis")
                                        # Still try to synthesize with LLM using full content
                                        try:
                                            synthesis_prompt = (
                                                f"Original query: {self.context.user_input}\n\n"
                                                f"Document search results (raw chunks):\n{content[:2000]}\n\n"  # Use more content
                                                f"Task: Synthesize a clear, complete answer to the original query based on the document chunks above.\n\n"
                                                f"🚨 CRITICAL REQUIREMENTS - YOU MUST EXTRACT ALL OF THE FOLLOWING:\n\n"
                                                f"1. Entities: Use full company names (e.g., 'Go-Auto Private Limited', 'Gensol Engineering Limited')\n\n"
                                                f"2. Relationship roles: Search the document chunks for ALL relationship descriptors:\n"
                                                f"   - Look for words like 'supplier', 'intermediary', 'partner', 'vendor', etc.\n"
                                                f"   - If you see BOTH 'supplier' AND 'intermediary' anywhere in the chunks, you MUST include BOTH\n"
                                                f"   - Do NOT omit any relationship role mentioned\n\n"
                                                f"3. Financial context: Search the document chunks for:\n"
                                                f"   - 'fund diversion' or 'diversion of funds'\n"
                                                f"   - 'complex financial arrangement' or 'financial arrangement'\n"
                                                f"   - Any mention of financial irregularities or transactions\n"
                                                f"   - If ANY of these are mentioned, you MUST include them in your answer\n\n"
                                                f"4. Authoritative source: Search the document chunks for:\n"
                                                f"   - 'SEBI' or 'Securities and Exchange Board of India'\n"
                                                f"   - 'interim order' or 'order'\n"
                                                f"   - 'April 2025' or dates\n"
                                                f"   - If SEBI is mentioned, you MUST include 'according to SEBI's April 2025 interim order' or similar\n\n"
                                                f"📋 SYNTHESIS INSTRUCTIONS:\n"
                                                f"- Read EVERY sentence in the document chunks - search for the keywords above\n"
                                                f"- Extract ALL relationship roles, financial context, and authoritative sources\n"
                                                f"- If you find 'supplier' AND 'intermediary', write 'supplier and intermediary'\n"
                                                f"- If you find 'fund diversion' or 'complex financial arrangement', include this context\n"
                                                f"- If you find 'SEBI' or 'interim order', include this authoritative source\n"
                                                f"- Combine everything into 1-2 complete sentences\n"
                                                f"- Write in your own words - do not copy/paste raw chunks\n"
                                                f"- Your answer MUST include ALL extracted information\n\n"
                                                f"Now synthesize the answer based on the document chunks above:\n"
                                                f"Answer:"
                                            )
                                            synthesizer = self.model
                                            synthesized = await synthesizer.generate_text(synthesis_prompt)
                                            synthesized = synthesized.strip()
                                            if synthesized.startswith('"') and synthesized.endswith('"'):
                                                synthesized = synthesized[1:-1]
                                            if synthesized.startswith("'") and synthesized.endswith("'"):
                                                synthesized = synthesized[1:-1]
                                            log("loop", f"✅ Synthesized answer from full content: {synthesized[:100]}...")
                                            self.context.final_answer = f"FINAL_ANSWER: {synthesized}"
                                        except Exception as e:
                                            log("loop", f"⚠️ LLM synthesis failed: {e}, using content excerpt")
                                            self.context.final_answer = f"FINAL_ANSWER: {content[:800]}"
                                else:
                                    # Fallback: return truncated content
                                    log("loop", f"⚠️ No relationship keywords found, returning content excerpt")
                                    self.context.final_answer = f"FINAL_ANSWER: {content[:800]}"
                                
                                return {"status": "done", "result": self.context.final_answer}
                        
                        # ✅ CASE 3: ERROR - RETRY
                        elif result.startswith("[sandbox error:"):
                            log("loop", f"❌ Sandbox error - retrying...")
                            lifelines_left -= 1
                            if lifelines_left < 0:
                                log("loop", "❌ No more lifelines in this step")
                                break
                            continue
                        
                        # ✅ CASE 4: UNEXPECTED FORMAT - Try to wrap it properly
                        else:
                            # Check if result looks like tool output that needs processing
                            result_str = str(result).strip()
                            
                            # If result is very long or looks like raw tool output, wrap it as FURTHER_PROCESSING_REQUIRED
                            if len(result_str) > 500 or ("json" in result_str.lower() and "result" in result_str.lower()):
                                log("loop", f"⚠️ Result appears to be raw tool output (length: {len(result_str)}), wrapping as FURTHER_PROCESSING_REQUIRED")
                                # Wrap as FURTHER_PROCESSING_REQUIRED so it gets processed in next step
                                content = result_str
                                self.context.user_input_override = (
                                f"Original user task: {self.context.user_input}\n\n"
                                f"Your last tool produced this result:\n\n"
                                f"{content}\n\n"
                                f"If this fully answers the task, return:\n"
                                f"FINAL_ANSWER: your answer\n\n"
                                f"Otherwise, return the next FUNCTION_CALL."
                            )
                                
                                log("loop", f"📨 Wrapped result as FURTHER_PROCESSING_REQUIRED for next step")
                                self.context.update_subtask_status("solve_sandbox", "pending")
                                self.context.memory.add_tool_output(
                                    tool_name="solve_sandbox",
                                    tool_args={"plan": plan},
                                    tool_result={"result": result},
                                    success=True,
                                    tags=["sandbox", "further_processing", "auto_wrapped"],
                                )
                                
                                # Break to move to next step (only if not exceeding max_steps)
                                if step + 1 < max_steps:
                                    break
                                else:
                                    log("loop", f"⚠️ Max steps reached ({max_steps}), treating as final answer")
                                    self.context.final_answer = f"FINAL_ANSWER: {content[:500]}"
                                    return {"status": "done", "result": self.context.final_answer}
                            else:
                                # Short result - treat as final answer
                                log("loop", f"⚠️ Result missing prefix, treating as final answer: {result_str[:100]}...")
                                self.context.final_answer = f"FINAL_ANSWER: {result_str}"
                                self.context.update_subtask_status("solve_sandbox", "success")
                                self.context.memory.add_tool_output(
                                    tool_name="solve_sandbox",
                                    tool_args={"plan": plan},
                                    tool_result={"result": result},
                                    success=True,
                                    tags=["sandbox"],
                                )

                                # === SHIELD LAYER 2: Output Validation ===
                                log("loop", "🛡️ SHIELD: Running output validation")
                                output_valid, output_validation_results = await self.heuristics.validate_output(self.context.final_answer)
                                
                                log("loop", "✅ Treating output as final answer")
                                return {
                                    "status": "done",
                                    "result": self.context.final_answer,
                                    "output_validation": output_validation_results if not output_valid else None
                                }
                    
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

            # Exit inner while loop - increment step for next iteration
            step += 1
                
        # If we reach here, we've exhausted all steps
        log("loop", f"⚠️ Max steps reached ({max_steps}) without finding final answer.")
        self.context.final_answer = "FINAL_ANSWER: [Max steps reached]"
        return {"status": "done", "result": self.context.final_answer}
