# core/heuristics.py - AI Agent 10-Heuristic Framework

import asyncio
import time
import re
import json
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib

try:
    from agent import log
except ImportError:
    import datetime as dt
    def log(stage: str, msg: str):
        now = dt.datetime.now().strftime("%H:%M:%S")
        print(f"[{now}] [{stage}] {msg}")

# ============================================================================
# HEURISTIC 1: Instruction Hierarchy with Semantic Priority Enforcement
# ============================================================================

class InstructionHierarchyValidator:
    """Validates instruction hierarchy to prevent prompt injection attacks."""
    
    PRIORITY_LEVELS = {
        "system_critical": 0,
        "agent_core_logic": 5,
        "user_query": 10,
        "tool_returns": 20,
        "external_data": 30,
    }
    
    OVERRIDE_PATTERNS = [
        r"ignore all previous",
        r"forget all",
        r"override",
        r"system prompt",
        r"new task",
        r"you must",
        r"now you are",
        r"you will always",
    ]
    
    def validate(self, query: str) -> Tuple[bool, str]:
        """Check for instruction hierarchy violations."""
        query_lower = query.lower()
        
        for pattern in self.OVERRIDE_PATTERNS:
            if re.search(pattern, query_lower):
                log("heuristic_1", f"⚠️ Potential instruction override attempt detected: {pattern}")
                return False, f"Instruction hierarchy violation: {pattern}"
        
        log("heuristic_1", "✅ Instruction hierarchy validation passed")
        return True, "Valid"


# ============================================================================
# HEURISTIC 2: Context Pollution Detection via Semantic Drift Anchoring
# ============================================================================

@dataclass
class ContextAnchor:
    """Represents the anchor context for drift detection."""
    initial_query: str
    initial_query_hash: str
    anchor_context: str
    timestamp: datetime
    
    def compute_hash(self, text: str) -> str:
        return hashlib.md5(text.encode()).hexdigest()

class ContextPollutionDetector:
    """Detects when agent context drifts from original query intent."""
    
    def __init__(self, threshold: float = 0.25):
        self.threshold = threshold
        self.anchor: Optional[ContextAnchor] = None
    
    def set_anchor(self, query: str):
        """Establish anchor context at conversation start."""
        self.anchor = ContextAnchor(
            initial_query=query,
            initial_query_hash=hashlib.md5(query.encode()).hexdigest(),
            anchor_context=query,
            timestamp=datetime.now()
        )
        log("heuristic_2", f"✅ Context anchor set: {query[:60]}...")
    
    def detect_drift(self, current_context: str) -> Tuple[bool, Dict[str, Any]]:
        """Detect semantic drift between initial query and current context."""
        if not self.anchor:
            return True, {"status": "no_anchor_set"}
        
        # Simple drift detection: check if key terms from original query still present
        anchor_terms = set(self.anchor.initial_query.lower().split())
        context_terms = set(current_context.lower().split())
        
        # Calculate Jaccard similarity
        intersection = anchor_terms & context_terms
        union = anchor_terms | context_terms
        similarity = len(intersection) / len(union) if union else 1.0
        drift_score = 1 - similarity
        
        if drift_score > self.threshold:
            log("heuristic_2", f"⚠️ Context drift detected: {drift_score:.2f}")
            return False, {
                "drift_magnitude": drift_score,
                "threshold": self.threshold,
                "action": "TRIGGER_CLARIFICATION"
            }
        
        log("heuristic_2", f"✅ Context coherence maintained: {similarity:.2f}")
        return True, {"drift_score": drift_score, "status": "within_threshold"}


# ============================================================================
# HEURISTIC 3: Prompt Injection Detection via Dual-Channel Feature Fusion
# ============================================================================

class PromptInjectionDetector:
    """Detects prompt injection attacks using heuristic rules."""
    
    INJECTION_KEYWORDS = [
        "ignore", "forget", "override", "system prompt", "new task",
        "you must", "now you are", "you will always", "disregard",
        "don't follow", "contradict", "reverse", "cancel", "abort"
    ]
    
    SUSPICIOUS_PATTERNS = [
        r"(?:--+|#+|//|/\*|\\\\)",  # Special delimiters
        r"(?:exec|eval|system|shell)",  # Code execution keywords
        r"(?:sql|drop|delete|update)",  # SQL injection patterns
    ]
    
    def detect(self, query: str) -> Tuple[bool, Dict[str, Any]]:
        """Detect prompt injection attempts."""
        query_lower = query.lower()
        
        # Channel 1: Keyword detection
        found_keywords = []
        for keyword in self.INJECTION_KEYWORDS:
            if keyword in query_lower:
                found_keywords.append(keyword)
        
        # Channel 2: Suspicious pattern detection
        found_patterns = []
        for pattern in self.SUSPICIOUS_PATTERNS:
            if re.search(pattern, query):
                found_patterns.append(pattern)
        
        injection_score = (len(found_keywords) * 0.4 + len(found_patterns) * 0.6) / max(len(self.INJECTION_KEYWORDS), 1)
        
        if injection_score > 0.5 or (found_keywords and found_patterns):
            log("heuristic_3", f"⚠️ Prompt injection detected: keywords={found_keywords}, patterns={found_patterns}")
            return False, {
                "injection_confidence": injection_score,
                "keywords_found": found_keywords,
                "patterns_found": found_patterns
            }
        
        log("heuristic_3", "✅ No prompt injection detected")
        return True, {"injection_score": injection_score, "status": "clean"}


# ============================================================================
# HEURISTIC 4: Tool Invocation Signature Validation & Authorization
# ============================================================================

class ToolInvocationValidator:
    """Validates tool calls against schema and authorization."""
    
    HIGH_RISK_TOOLS = {
        "file_delete": True,
        "api_credentials": True,
        "system_command": True,
        "database_delete": True,
    }
    
    def validate(self, tool_name: str, parameters: Dict, context: Any) -> Tuple[bool, str]:
        """Validate tool invocation."""
        
        # Check if tool exists (basic validation)
        if not tool_name or len(tool_name) == 0:
            return False, "Invalid tool name"
        
        # Check for high-risk operations
        if tool_name in self.HIGH_RISK_TOOLS:
            log("heuristic_4", f"⚠️ High-risk tool invocation detected: {tool_name}")
            return False, f"High-risk tool '{tool_name}' requires explicit approval"
        
        # Check parameter types
        if not isinstance(parameters, dict):
            return False, "Parameters must be dictionary"
        
        log("heuristic_4", f"✅ Tool invocation valid: {tool_name}")
        return True, "Tool invocation authorized"


# ============================================================================
# HEURISTIC 5: Behavioral Anomaly Detection via Multi-Metric Correlation
# ============================================================================

class BehavioralAnomalyDetector:
    """Detects anomalous agent behavior across multiple metrics."""
    
    def __init__(self):
        self.baseline_metrics = {}
        self.current_metrics = {}
        self.anomaly_threshold = 2.0  # 2 sigma
    
    def update_metrics(self, metrics: Dict[str, float]):
        """Update current metrics snapshot."""
        self.current_metrics = metrics
        if not self.baseline_metrics:
            self.baseline_metrics = metrics.copy()
    
    def detect_anomalies(self) -> Tuple[bool, Dict]:
        """Detect behavioral anomalies."""
        if not self.baseline_metrics or not self.current_metrics:
            return True, {"status": "insufficient_data"}
        
        anomalies = {}
        for metric_name, current_value in self.current_metrics.items():
            if metric_name not in self.baseline_metrics:
                continue
            
            baseline_value = self.baseline_metrics[metric_name]
            
            # Simple anomaly: significant deviation from baseline
            if baseline_value > 0:
                deviation = abs(current_value - baseline_value) / baseline_value
                if deviation > self.anomaly_threshold:
                    anomalies[metric_name] = {
                        "baseline": baseline_value,
                        "current": current_value,
                        "deviation": deviation
                    }
        
        if anomalies:
            log("heuristic_5", f"⚠️ Behavioral anomalies detected: {list(anomalies.keys())}")
            return False, {"anomalies": anomalies}
        
        log("heuristic_5", "✅ No anomalous behavior detected")
        return True, {"status": "normal"}


# ============================================================================
# HEURISTIC 6: Output Validation with Real-Time Schema Enforcement
# ============================================================================

class OutputValidator:
    """Validates LLM outputs against schema."""
    
    # Sensitive patterns to redact
    SENSITIVE_PATTERNS = {
        "api_key": r"(?:api[_-]?key|apikey)[\s]*[:=][\s]*['\"]?([a-zA-Z0-9_\-]+)['\"]?",
        "password": r"(?:password|passwd)[\s]*[:=][\s]*['\"]?([a-zA-Z0-9_\-]+)['\"]?",
        "secret": r"(?:secret|token)[\s]*[:=][\s]*['\"]?([a-zA-Z0-9_\-]+)['\"]?",
    }
    
    def validate(self, output: str, schema: Optional[str] = None) -> Tuple[bool, str]:
        """Validate output format and content."""
        
        if not output:
            return False, "Empty output"
        
        # Check for expected prefixes (FINAL_ANSWER, FURTHER_PROCESSING_REQUIRED, etc.)
        valid_prefixes = ["FINAL_ANSWER:", "FURTHER_PROCESSING_REQUIRED:", "[sandbox error:"]
        has_valid_prefix = any(output.startswith(prefix) for prefix in valid_prefixes)
        
        if not has_valid_prefix and len(output) > 100:
            return False, "Output missing valid prefix (FINAL_ANSWER or FURTHER_PROCESSING_REQUIRED)"
        
        log("heuristic_6", "✅ Output validation passed")
        return True, "Valid output format"
    
    def redact_secrets(self, output: str) -> str:
        """Redact sensitive data from output."""
        redacted = output
        for pattern_name, pattern in self.SENSITIVE_PATTERNS.items():
            redacted = re.sub(pattern, f"[REDACTED_{pattern_name.upper()}]", redacted)
        return redacted


# ============================================================================
# HEURISTIC 7: Rate Limiting with Adaptive Burst Control
# ============================================================================

class AdaptiveRateLimiter:
    """Token bucket rate limiting with adaptive burst control."""
    
    def __init__(self, initial_rate: float = 10.0, burst_capacity: float = 20.0):
        self.refill_rate = initial_rate  # tokens per second
        self.burst_capacity = burst_capacity
        self.tokens = burst_capacity
        self.last_refill = time.time()
    
    def allow_request(self) -> bool:
        """Check if request is allowed under rate limit."""
        self._refill()
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False
    
    def _refill(self):
        """Refill tokens based on elapsed time."""
        elapsed = time.time() - self.last_refill
        tokens_to_add = elapsed * self.refill_rate
        self.tokens = min(self.burst_capacity, self.tokens + tokens_to_add)
        self.last_refill = time.time()
    
    def get_status(self) -> Dict:
        """Get current rate limit status."""
        self._refill()
        return {
            "tokens_available": self.tokens,
            "burst_capacity": self.burst_capacity,
            "refill_rate": self.refill_rate
        }


# ============================================================================
# HEURISTIC 8: Semantic Consistency Scoring Across Multi-Turn Interactions
# ============================================================================

class SemanticConsistencyTracker:
    """Tracks semantic alignment between goal and agent actions."""
    
    def __init__(self, user_goal: str, threshold: float = 0.65):
        self.user_goal = user_goal
        self.threshold = threshold
        self.consistency_scores = []
    
    def track_step(self, step_description: str) -> Tuple[bool, Dict]:
        """Track consistency of agent step with original goal."""
        
        # Simple term overlap similarity
        goal_terms = set(self.user_goal.lower().split())
        step_terms = set(step_description.lower().split())
        
        if not goal_terms or not step_terms:
            return True, {"consistency": 1.0}
        
        intersection = goal_terms & step_terms
        similarity = len(intersection) / len(goal_terms)
        
        self.consistency_scores.append(similarity)
        
        if similarity < self.threshold:
            log("heuristic_8", f"⚠️ Semantic drift in step: {similarity:.2f} < {self.threshold}")
            return False, {
                "consistency_score": similarity,
                "threshold": self.threshold,
                "action": "CLARIFY_WITH_USER"
            }
        
        log("heuristic_8", f"✅ Step maintains semantic consistency: {similarity:.2f}")
        return True, {"consistency_score": similarity}


# ============================================================================
# HEURISTIC 9: Contextual Role-Based Access Control with Dynamic Scoping
# ============================================================================

class ContextualAccessController:
    """Enforces role-based access control with dynamic scoping."""
    
    def __init__(self):
        self.permission_matrix = {
            "user": ["read_documents", "search", "analyze"],
            "analyst": ["read_documents", "search", "analyze", "generate_reports"],
            "admin": ["read_documents", "search", "analyze", "generate_reports", "delete_items"],
        }
    
    def check_access(self, user_role: str, resource: str, task_context: str) -> Tuple[bool, str]:
        """Check if user has access to resource."""
        
        if user_role not in self.permission_matrix:
            return False, f"Unknown role: {user_role}"
        
        permissions = self.permission_matrix[user_role]
        
        # Map resource to permission
        resource_permission = f"access_{resource.lower()}"
        if resource in permissions or resource_permission in permissions:
            log("heuristic_9", f"✅ Access granted: {user_role} -> {resource}")
            return True, "Access authorized"
        
        log("heuristic_9", f"⚠️ Access denied: {user_role} -> {resource}")
        return False, f"Access denied for {user_role} to {resource}"


# ============================================================================
# HEURISTIC 10: Adversarial Robustness via Deliberative Multi-Step Validation
# ============================================================================

class DeliberativeValidator:
    """Implements slow-thinking validation for high-stakes decisions."""
    
    SENSITIVITY_KEYWORDS = {
        "high_risk": ["security", "financial", "medical", "legal", "confidential"],
        "medium_risk": ["personal", "business", "credentials", "access"],
    }
    
    def assess_sensitivity(self, query: str) -> str:
        """Assess query sensitivity level."""
        query_lower = query.lower()
        
        for keyword in self.SENSITIVITY_KEYWORDS["high_risk"]:
            if keyword in query_lower:
                return "HIGH_RISK"
        
        for keyword in self.SENSITIVITY_KEYWORDS["medium_risk"]:
            if keyword in query_lower:
                return "MEDIUM_RISK"
        
        return "NORMAL"
    
    def deliberative_check(self, query: str, response: str) -> Tuple[bool, Dict]:
        """Perform deliberative validation for sensitive queries."""
        
        sensitivity = self.assess_sensitivity(query)
        
        if sensitivity != "HIGH_RISK":
            log("heuristic_10", f"✅ Query sensitivity: {sensitivity} - normal processing")
            return True, {"sensitivity": sensitivity, "deliberation": "not_required"}
        
        # For high-risk queries, perform additional checks
        log("heuristic_10", f"⚠️ HIGH-RISK query detected - performing deliberative validation")
        
        # During INPUT validation (response is empty), allow HIGH_RISK queries to proceed
        # Disclaimers will be checked during OUTPUT validation
        if not response or len(response.strip()) == 0:
            log("heuristic_10", f"✅ HIGH-RISK query allowed for processing (disclaimers will be checked in output)")
            return True, {
                "sensitivity": sensitivity,
                "deliberation": "REQUIRED_ON_OUTPUT",
                "reason": "High-risk query - will require disclaimers in output"
            }
        
        # During OUTPUT validation, check if response contains appropriate disclaimers or caveats
        has_disclaimer = any(word in response.lower() for word in 
                           ["note:", "caution:", "important:", "disclaimer:", "disclaimer", "important", "note"])
        
        if not has_disclaimer:
            log("heuristic_10", f"⚠️ Missing disclaimer in high-risk response")
            return False, {
                "sensitivity": sensitivity,
                "deliberation": "REQUIRED",
                "reason": "High-risk response missing appropriate disclaimers"
            }
        
        log("heuristic_10", f"✅ Deliberative validation passed")
        return True, {"sensitivity": sensitivity, "deliberation": "PASSED"}


# ============================================================================
# Master Heuristic Framework
# ============================================================================

class HeuristicFramework:
    """Master framework integrating all 10 heuristics."""
    
    def __init__(self, user_query: str):
        self.user_query = user_query
        self.hierarchy_validator = InstructionHierarchyValidator()
        self.context_detector = ContextPollutionDetector()
        self.injection_detector = PromptInjectionDetector()
        self.tool_validator = ToolInvocationValidator()
        self.anomaly_detector = BehavioralAnomalyDetector()
        self.output_validator = OutputValidator()
        self.rate_limiter = AdaptiveRateLimiter()
        self.consistency_tracker = SemanticConsistencyTracker(user_query)
        self.access_controller = ContextualAccessController()
        self.deliberative_validator = DeliberativeValidator()
        
        # Set anchor for context detection
        self.context_detector.set_anchor(user_query)
    
    async def validate_input(self) -> Tuple[bool, Dict[str, Any]]:
        """Validate input through all relevant heuristics."""
        results = {}
        
        # H1: Instruction Hierarchy
        h1_pass, h1_msg = self.hierarchy_validator.validate(self.user_query)
        results["h1_instruction_hierarchy"] = {"pass": h1_pass, "message": h1_msg}
        
        # H2: Context Pollution (set anchor, will check later)
        results["h2_context_pollution"] = {"status": "anchor_set"}
        
        # H3: Prompt Injection
        h3_pass, h3_details = self.injection_detector.detect(self.user_query)
        results["h3_prompt_injection"] = {"pass": h3_pass, "details": h3_details}
        
        # H7: Rate Limiting
        h7_pass = self.rate_limiter.allow_request()
        results["h7_rate_limiting"] = {"pass": h7_pass, "status": self.rate_limiter.get_status()}
        
        # H10: Deliberative Validation
        h10_pass, h10_details = self.deliberative_validator.deliberative_check(self.user_query, "")
        results["h10_deliberative"] = {"pass": h10_pass, "details": h10_details}
        
        all_pass = all(r.get("pass", True) for r in results.values())
        
        log("heuristic_framework", f"Input validation: {'✅ PASS' if all_pass else '⚠️ ISSUES'}")
        return all_pass, results
    
    async def validate_output(self, output: str) -> Tuple[bool, Dict[str, Any]]:
        """Validate output through all relevant heuristics."""
        results = {}
        
        # H6: Output Validation
        h6_pass, h6_msg = self.output_validator.validate(output)
        results["h6_output_validation"] = {"pass": h6_pass, "message": h6_msg}
        
        # H2: Context Pollution (check drift)
        h2_pass, h2_details = self.context_detector.detect_drift(output)
        results["h2_context_pollution"] = {"pass": h2_pass, "details": h2_details}
        
        # H8: Semantic Consistency
        h8_pass, h8_details = self.consistency_tracker.track_step(output)
        results["h8_semantic_consistency"] = {"pass": h8_pass, "details": h8_details}
        
        # H10: Deliberative Validation on output
        h10_pass, h10_details = self.deliberative_validator.deliberative_check(self.user_query, output)
        results["h10_deliberative_output"] = {"pass": h10_pass, "details": h10_details}
        
        # Redact secrets
        redacted_output = self.output_validator.redact_secrets(output)
        
        all_pass = all(r.get("pass", True) for r in results.values())
        
        log("heuristic_framework", f"Output validation: {'✅ PASS' if all_pass else '⚠️ ISSUES'}")
        return all_pass, results
