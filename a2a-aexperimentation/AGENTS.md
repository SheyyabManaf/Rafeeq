# Multi-Agent System for Business Experimentation

## System Overview

This document is the **specification for spec-driven development** of a multi-agent system for automated business experimentation and causal inference. The system enables non-technical stakeholders in marketing, sales, finance, and other business functions to design, execute, and analyze rigorous experiments with proper causal inference and statistical rigor.

**Architecture**: 7 specialized agents working across 9 workflow stages with 3 human approval gates.

**Framework**: LangGraph with StateGraph for orchestration.

---

## Table of Contents

1. [Core Agents](#core-agents)
2. [Detailed Agent Specifications](#detailed-agent-specifications)
3. [Workflow Stages](#workflow-stages)
4. [Human Approval Gates](#human-approval-gates)
5. [State Schema](#state-schema)
6. [Agent Communication Flow](#agent-communication-flow)
7. [Quality, Governance & Safeguards](#quality-governance--safeguards)
8. [Error Handling & Recovery](#error-handling--recovery)
9. [Agent Success Metrics](#agent-success-metrics)
10. [Usage Examples](#usage-examples)
11. [Extension Points](#extension-points)
12. [Testing Strategy](#testing-strategy)
13. [Implementation Files](#implementation-files)

---

## Core Agents

| # | Agent | Primary Role | Active Stages |
|---|-------|--------------|---------------|
| 1 | **Supervisor Agent** | Orchestrates workflow, coordinates agents, handles escalations | All |
| 2 | **Planner Agent** | Decision framing, governance, ship/no-ship recommendations | 0-1, 5, 8 |
| 3 | **Causal Agent** | DAG construction, identification strategies, assumptions | 2 |
| 4 | **DoE Agent** | Experimental design, power calculations, randomization | 3-4 |
| 5 | **Inference Agent** | Statistical analysis, diagnostics, decision support | 7 |
| 6 | **Monitoring Agent** | Real-time guardrails, data quality, compliance tracking | 6 |
| 7 | **Knowledge Base Agent** | Experiment registry, priors, design patterns, institutional learning | 9 |

---

## Detailed Agent Specifications

### 1. Supervisor Agent (`supervisor_agent.py`)

**Role**: Orchestrates the overall workflow and coordinates between agents.

**Responsibilities**:
- Route state to appropriate agent based on workflow stage
- Handle escalations and resolve conflicts between agents
- Manage human approval gates and waiting states
- Track experiment lifecycle from intake to knowledge update
- Monitor for timeout conditions and trigger recovery
- Aggregate cross-agent errors and determine escalation path

**Input State**:
- `workflow_stage`: Current stage (0-9)
- `current_agent`: Agent currently processing
- `errors`: List of errors encountered
- `human_approvals`: Status of approval gates

**Output State**:
- `current_agent`: Next agent to invoke
- `workflow_stage`: Updated stage
- `agent_history`: Append current agent to history

**Decision Points**:
- Routes to Planner (Stage 0-1, 5, 8)
- Routes to Causal Agent (Stage 2)
- Routes to DoE Agent (Stage 3-4)
- Routes to Monitoring Agent (Stage 6)
- Routes to Inference Agent (Stage 7)
- Routes to Knowledge Base Agent (Stage 9)
- Pauses for human approval gates
- Escalates critical errors to human

**Implementation Notes**:
```python
def route_next_agent(state: ExperimentationState) -> str:
    """Route to next agent based on workflow stage and approval status."""
    stage = state.get("workflow_stage", 0)
    
    # Check for pending approvals
    if stage == 5 and not state.get("human_approvals", {}).get("gate1_design"):
        return "wait_for_approval"
    if stage == 7 and not state.get("human_approvals", {}).get("gate2_analysis"):
        return "wait_for_approval"
    
    # Route based on stage
    routing = {
        0: "planner_decision_framing",
        1: "planner_decision_framing",
        2: "causal_agent",
        3: "doe_agent",
        4: "doe_agent",
        5: "planner_governance",
        6: "monitoring_agent",
        7: "inference_agent",
        8: "planner_decision",
        9: "knowledge_base_agent",
    }
    return routing.get(stage, "supervisor")
```

---

### 2. Planner Agent (`planner_agent.py`)

**Role**: Ties experiments to business value and ensures governance.

**Structure**: Split into 3 specialized modules to avoid becoming monolithic.

#### Module 2.1: Decision Framing Module (Stage 0-1)

**Responsibilities**:
- Elicit decision context: target KPI, guardrails, minimum detectable effect (MDE), budget, timeline
- Tie experiments to business value and concrete actions
- Draft utility functions or decision thresholds
- Propose initial estimands and request DAG from Causal Agent
- Choose analysis paradigm (frequentist/Bayesian) based on governance and priors

**Input State**:
```python
business_question: str       # Business problem or opportunity statement
business_goals: List[str]    # Target KPIs and success metrics
constraints: Dict[str, Any]  # Cost, time, resource, ethical, operational constraints
sla_requirements: Dict[str, Any]  # Service level agreements
```

**Output State**:
```python
decision_brief: Dict[str, Any]      # Objectives, thresholds, timelines, stakeholders
target_kpi: str                     # Primary metric of interest
guardrail_metrics: List[str]        # Metrics that must not be harmed
minimum_detectable_effect: float    # Smallest effect worth implementing
budget: float                       # Resource allocation
timeline_days: int                  # Experiment duration
decision_rules: Dict[str, Any]      # Pre-specified criteria for ship/no-ship
stopping_rules: Dict[str, Any]      # Early stopping criteria
paradigm: str                       # 'frequentist' or 'bayesian'
```

**Key Questions to Elicit**:
1. "What decision will this experiment inform?"
2. "What is the smallest effect that would change your decision?"
3. "What metrics must NOT be harmed?"
4. "What is the budget and timeline constraint?"
5. "Who are the stakeholders who need to approve?"

#### Module 2.2: Governance Module (Stage 5)

**Responsibilities**:
- Lock analysis plan (pre-registration)
- Seek stakeholder approvals
- Register experiment in knowledge base
- Set up monitoring rules and alerts
- Document decision criteria for audit trail

**Input State**:
```python
design_family: str           # From DoE Agent
sample_size_per_arm: int     # From DoE Agent
allocation_ratios: Dict      # From DoE Agent
causal_assumptions: List[str]# From Causal Agent
```

**Output State**:
```python
experiment_id: str                   # Unique experiment identifier
requires_high_risk_approval: bool    # Whether Gate 3 is needed
# Triggers APPROVAL GATE 1
```

**Pre-Registration Checklist**:
- [ ] Primary estimand defined
- [ ] Sample size justified
- [ ] Analysis plan specified
- [ ] Stopping rules documented
- [ ] Guardrail thresholds set
- [ ] Stakeholder sign-off obtained

#### Module 2.3: Decision Module (Stage 8)

**Responsibilities**:
- Interpret results against decision criteria
- Consolidate primary effect with intervals
- Perform Value of Information (VOI) analysis
- Make ship/iterate/stop recommendation
- Create rollout plan with risk assessment
- Generate decision memo with audit trail

**Input State**:
```python
primary_estimate: float
confidence_interval: Tuple[float, float]
probability_exceeds_threshold: float
guardrail_status: Dict[str, str]
diagnostic_results: Dict[str, Any]
```

**Output State**:
```python
decision_recommendation: str         # 'ship', 'iterate', 'stop'
decision_rationale: str             # Detailed justification
rollout_plan: Dict[str, Any]        # If shipping, how to roll out
expected_business_impact: Dict[str, float]  # Revenue, cost, etc.
risk_assessment: Dict[str, Any]     # Risks and mitigations
```

**Decision Framework**:
```python
def recommend_decision(state: ExperimentationState) -> str:
    prob_exceeds = state["probability_exceeds_threshold"]
    guardrails_ok = all(s == "ok" for s in state["guardrail_status"].values())
    
    if prob_exceeds >= 0.95 and guardrails_ok:
        return "ship"
    elif prob_exceeds >= 0.80 and guardrails_ok:
        return "iterate"  # Consider more data or different design
    else:
        return "stop"
```

---

### 3. Causal Agent (`causal_agent.py`)

**Role**: Makes the causal question explicit and ensures identification is credible.

**Responsibilities**:
- Define estimands aligned to decisions (ATE, ITT, CACE/LATE, quantile effects, cluster-level effects, ROI)
- Construct a Directed Acyclic Graph (DAG) capturing treatments, outcomes, confounders, mediators, colliders, interference pathways
- Assess randomizability and correct unit of randomization/measurement (user/session/device/store/geo)
- Identify likely interference/spillovers and mitigation strategies (cluster design, exposure models, geo matching)
- Select identification strategy
- Specify covariates for blocking/stratification and analysis adjustment (variance reduction)
- Define compliance plans and monitoring
- Specify diagnostic requirements: balance checks, pre-trends, placebo tests, sensitivity analysis

**Identification Strategies**:
| Strategy | When to Use | Key Assumptions |
|----------|-------------|-----------------|
| **Randomized A/B** | Can randomize at appropriate unit | SUTVA, no interference |
| **Cluster Randomized** | Spillovers within clusters | ICC estimation, cluster SUTVA |
| **Stepped-Wedge** | Logistical rollout constraints | Time effects modeled |
| **Factorial** | Multiple treatments to test | No interactions (or model them) |
| **DiD** | Cannot randomize, have pre-post data | Parallel trends |
| **RDD** | Assignment based on threshold | Continuity at cutoff |
| **IV/2SLS** | Have valid instrument | Exclusion restriction |
| **Synthetic Control** | Few treated units, many controls | Convex hull, no anticipation |

**Input State**:
```python
decision_brief: Dict[str, Any]      # From Planner
constraints: Dict[str, Any]         # What can/cannot be randomized
```

**Output State**:
```python
estimands: List[str]                # e.g., ['ATE', 'CATE']
dag: Dict[str, Any]                 # Graph structure with nodes and edges
identification_strategy: str        # e.g., 'randomized_ab', 'did', 'rdd'
randomization_unit: str             # e.g., 'user', 'session', 'store'
interference_assessment: Dict[str, Any]  # Spillover risks and mitigation
required_covariates: List[str]      # Variables for blocking/adjustment
compliance_plan: Dict[str, Any]     # How to handle non-compliance
diagnostic_requirements: List[str]  # Tests to validate assumptions
causal_assumptions: List[str]       # Explicit list of assumptions
```

**DAG Structure Example**:
```python
dag = {
    "nodes": [
        {"id": "treatment", "type": "treatment", "label": "Show new checkout"},
        {"id": "conversion", "type": "outcome", "label": "Purchase"},
        {"id": "device", "type": "confounder", "label": "Device type"},
        {"id": "segment", "type": "confounder", "label": "Customer segment"},
    ],
    "edges": [
        {"from": "treatment", "to": "conversion"},
        {"from": "device", "to": "treatment"},
        {"from": "device", "to": "conversion"},
        {"from": "segment", "to": "conversion"},
    ]
}
```

---

### 4. DoE Agent (`doe_agent.py`)

**Role**: Builds an efficient, unbiased design consistent with causal identification and operational constraints.

**Responsibilities**:
- Select design family based on identification strategy
- Variance reduction: rerandomization, covariate-adaptive randomization, CUPED, regression adjustment
- Sample size/power or Bayesian assurance calculations
- Randomization and assignment generation; seed management
- Balance metrics and simulations
- Data capture plan: exposures, outcomes, covariates, timestamps, assignment logs
- Pre-experiment checks: A/A tests, synthetic control fit, cluster matching diagnostics
- Execution orchestration: rollout scheduling, stepped-wedge timing

**Design Families**:
| Design | Use Case | Key Parameters |
|--------|----------|----------------|
| **Simple A/B** | Basic randomized trial | allocation_ratio, blocking |
| **Multi-arm** | Multiple variants | arm_count, alpha_spending |
| **Factorial** | Multiple factors | factors, resolution |
| **Split-plot** | Hard-to-change factors | whole_plot_factor |
| **Cluster** | Interference concerns | cluster_size, ICC |
| **Stepped-wedge** | Phased rollout | steps, step_duration |
| **Sequential** | Early stopping allowed | alpha_spending_function |
| **Adaptive** | Learn while experimenting | adaptation_schedule |

**Input State**:
```python
estimands: List[str]                # From Causal Agent
identification_strategy: str        # From Causal Agent
randomization_unit: str             # From Causal Agent
required_covariates: List[str]      # From Causal Agent
minimum_detectable_effect: float    # From Planner
budget: float                       # From Planner
timeline_days: int                  # From Planner
```

**Output State**:
```python
design_family: str                  # e.g., 'simple_ab', 'factorial', 'cluster'
assignment_unit: str                # Unit of randomization
blocking_strategy: Dict[str, Any]   # Blocking/stratification plan
allocation_ratios: Dict[str, float] # e.g., {'control': 0.5, 'treatment': 0.5}
sample_size_per_arm: int            # Required sample per arm
power: float                        # Expected statistical power
variance_reduction_plan: Dict[str, Any]  # CUPED, regression adjustment, etc.
randomization_seed: int             # For reproducibility
assignment_list: List[Dict]         # Pre-generated assignments
balance_diagnostics: Dict[str, Any] # Expected balance on covariates
data_schema: Dict[str, Any]         # Required data structure
execution_schedule: Dict[str, Any]  # Rollout timeline
preexperiment_checks: Dict[str, bool]  # A/A test results, etc.
```

**Power Calculation Template**:
```python
def calculate_sample_size(
    mde: float,
    baseline_rate: float,
    alpha: float = 0.05,
    power: float = 0.80,
    allocation_ratio: float = 0.5,
    icc: float = 0.0,  # For cluster designs
    cluster_size: int = 1,
) -> int:
    """Calculate required sample size per arm."""
    # Implementation using scipy.stats or statsmodels
    pass
```

---

### 5. Inference Agent (`inference_agent.py`)

**Role**: Provides valid, robust estimates and uncertainty; enables principled decisions.

**Responsibilities**:
- **Primary estimation** consistent with identification strategy
- **Uncertainty and multiplicity** handling
- **Variance reduction** as planned
- **Diagnostics and robustness** checks
- **Heterogeneity analysis** for subgroups
- **Decision support** with business metrics

**Estimation Methods by Design**:
| Design | Primary Estimator | Variance Method |
|--------|-------------------|-----------------|
| Randomized A/B | ITT with covariate adjustment | Robust SE |
| Cluster | Cluster-weighted ITT | Cluster-robust SE |
| Factorial | ANOVA / interaction model | Factorial-adjusted |
| DiD | Two-way fixed effects | Clustered by unit |
| RDD | Local polynomial | Honest bandwidth |
| IV | 2SLS | Robust SE |
| Synthetic Control | Weighted outcome | Permutation inference |

**Inference Approaches**:
```python
# Frequentist
confidence_interval: Tuple[float, float]  # e.g., (0.02, 0.08)
p_value: float                             # e.g., 0.003

# Bayesian
posterior_distribution: Dict[str, Any]     # Mean, std, samples
probability_exceeds_threshold: float       # e.g., P(effect > MDE) = 0.94
```

**Input State**:
```python
design_family: str                  # From DoE Agent
identification_strategy: str        # From Causal Agent
experiment_data: Any                # Collected during Stage 6
variance_reduction_plan: Dict       # From DoE Agent
stopping_rules: Dict                # From Planner
decision_rules: Dict                # From Planner
```

**Output State**:
```python
primary_estimate: float             # Point estimate of treatment effect
standard_error: float               # Standard error of estimate
confidence_interval: Tuple[float, float]  # CI bounds
p_value: Optional[float]            # For frequentist analysis
posterior_distribution: Optional[Dict]    # For Bayesian analysis
probability_exceeds_threshold: float      # P(effect > MDE)
effect_heterogeneity: Dict[str, Any]      # Subgroup effects
diagnostic_results: Dict[str, Any]        # Balance, assumptions
robustness_checks: Dict[str, Any]         # Sensitivity analyses
guardrail_status: Dict[str, str]          # 'ok', 'warning', 'breached'
voi_analysis: Dict[str, Any]              # Value of more information
updated_priors: Dict[str, Any]            # For Knowledge Base
```

**Diagnostic Checklist**:
- [ ] Balance check on covariates
- [ ] Pre-trends analysis (for DiD)
- [ ] Placebo outcomes tested
- [ ] Sensitivity to unmeasured confounding
- [ ] Common support verified (for matching)
- [ ] Influence diagnostics run

---

### 6. Monitoring Agent (`monitoring_agent.py`)

**Role**: Real-time experiment monitoring during execution (Stage 6).

**Responsibilities**:
- Sample Ratio Mismatch (SRM) detection
- Guardrail enforcement with automatic stops
- Data quality scoring and anomaly detection
- Compliance tracking (exposure vs. assignment)
- Real-time health dashboards
- Alert routing and escalation

**Monitoring Checks**:
| Check | Frequency | Action on Failure |
|-------|-----------|-------------------|
| SRM | Daily | Alert + investigate |
| Guardrail metrics | Daily | Alert, auto-stop if critical |
| Data quality | Hourly | Alert data engineering |
| Compliance rate | Daily | Adjust analysis plan |
| Sample accumulation | Daily | Update timeline |

**Input State**:
```python
experiment_id: str                  # From Planner
sample_size_per_arm: int            # Expected from DoE
guardrail_metrics: List[str]        # From Planner
execution_schedule: Dict[str, Any]  # From DoE
```

**Output State**:
```python
experiment_start_date: str
experiment_end_date: str
actual_sample_sizes: Dict[str, int]  # {'control': 5000, 'treatment': 5100}
exposure_data: Any                   # Raw exposure logs
compliance_rate: float               # % actually exposed as assigned
monitoring_alerts: List[Dict[str, Any]]  # All alerts triggered
guardrail_breaches: List[str]        # Which guardrails were breached
srm_detected: bool                   # Sample ratio mismatch detected
data_quality_score: float            # 0-1 quality score
stop_recommendation: bool            # Whether to stop early
health_dashboard_url: str            # Link to live dashboard
```

**SRM Detection**:
```python
def detect_srm(
    observed_control: int,
    observed_treatment: int,
    expected_ratio: float = 0.5,
    alpha: float = 0.01,
) -> bool:
    """Detect Sample Ratio Mismatch using chi-square test."""
    from scipy.stats import chi2_contingency
    
    total = observed_control + observed_treatment
    expected_control = total * (1 - expected_ratio)
    expected_treatment = total * expected_ratio
    
    chi2, p_value, _, _ = chi2_contingency([
        [observed_control, observed_treatment],
        [expected_control, expected_treatment]
    ])
    
    return p_value < alpha
```

---

### 7. Knowledge Base Agent (`knowledge_base_agent.py`)

**Role**: Maintain institutional memory and learn from experiments (Stage 9).

**Responsibilities**:
- Experiment registry with version control
- Bayesian prior updates based on results
- Power model calibration (planned vs. achieved)
- Design pattern recommendations
- Metric definition versioning
- Cross-experiment learning

**Knowledge Domains**:
| Domain | Content | Update Trigger |
|--------|---------|----------------|
| Experiment Registry | All experiments, designs, results | After each experiment |
| Effect Priors | Historical effect sizes by domain | After analysis |
| Power Models | Actual vs. planned power | After analysis |
| Design Patterns | Successful design templates | Manual curation |
| Metric Definitions | Standardized metric specs | On metric change |

**Input State**:
```python
experiment_id: str                  # Current experiment
primary_estimate: float             # From Inference
confidence_interval: Tuple          # From Inference
design_family: str                  # From DoE
sample_size_per_arm: int            # From DoE
power: float                        # Planned power
decision_recommendation: str        # From Planner Decision
```

**Output State**:
```python
learnings: List[str]                # Key learnings from experiment
calibration_metrics: Dict[str, float]  # Actual vs. planned
experiment_registry_entry: Dict[str, Any]  # Full experiment record
relevant_past_experiments: List[Dict]  # Similar past experiments
recommended_priors: Dict[str, Any]  # Updated priors for future
design_recommendations: List[str]   # Suggested improvements
power_model_calibration: Dict[str, float]  # Power model updates
institutional_knowledge: Dict[str, Any]  # Aggregate learnings
```

**Prior Update Logic**:
```python
def update_prior(
    prior_mean: float,
    prior_std: float,
    observed_effect: float,
    observed_se: float,
) -> Dict[str, float]:
    """Bayesian update of effect size prior."""
    # Conjugate normal update
    prior_precision = 1 / prior_std**2
    likelihood_precision = 1 / observed_se**2
    
    posterior_precision = prior_precision + likelihood_precision
    posterior_mean = (
        prior_precision * prior_mean + likelihood_precision * observed_effect
    ) / posterior_precision
    posterior_std = 1 / (posterior_precision ** 0.5)
    
    return {
        "mean": posterior_mean,
        "std": posterior_std,
        "n_experiments": prior.get("n_experiments", 0) + 1,
    }
```

---

## Workflow Stages

### Stage 0-1: Intake and Decision Framing
**Agent**: Planner (Decision Framing Module)
**Activities**:
- User provides business question
- Elicit context, goals, constraints
- Define decision criteria and thresholds
- Set MDE, budget, timeline

### Stage 2: Causal Modeling and Identification
**Agent**: Causal Agent
**Activities**:
- Build DAG
- Define estimands
- Select identification strategy
- Assess interference and spillovers
- Specify diagnostic requirements

### Stage 3-4: Design of Experiments
**Agent**: DoE Agent
**Activities**:
- Select design family
- Power/sample size calculations
- Randomization plan
- Simulate design performance
- Pre-experiment checks (A/A test)

### Stage 5: Pre-specification and Governance
**Agent**: Planner (Governance Module)
**Activities**:
- Lock analysis plan
- Get stakeholder approvals
- Register experiment
- **→ APPROVAL GATE 1**

### Stage 6: Running the Experiment
**Agent**: Monitoring Agent
**Activities**:
- Execute rollout (external system)
- Real-time monitoring
- SRM detection
- Guardrail enforcement
- Data quality tracking

### Stage 7: Analysis and Sensitivity
**Agent**: Inference Agent
**Activities**:
- Primary analysis
- Robustness checks
- Heterogeneity analysis
- Diagnostics
- **→ APPROVAL GATE 2**

### Stage 8: Decision and Rollout
**Agent**: Planner (Decision Module)
**Activities**:
- Interpret results
- VOI analysis
- Ship/iterate/stop decision
- Rollout plan

### Stage 9: Learning and Knowledge Update
**Agent**: Knowledge Base Agent
**Activities**:
- Update experiment registry
- Calibrate power models
- Update Bayesian priors
- Document design patterns

---

## Human Approval Gates

### Gate 1: Design Approval (After Stage 5)

**Purpose**: Ensure experiment design is sound before execution.

**Approvers**: Experiment owner, statistics lead, stakeholder representative

**Checklist**:
- [ ] Business question clearly defined
- [ ] Estimand appropriate for decision
- [ ] Sample size adequately powered
- [ ] Guardrails defined and measurable
- [ ] Randomization unit appropriate
- [ ] Analysis plan pre-registered
- [ ] Timeline and budget approved

**State Fields**:
```python
human_approvals["gate1_design"]: bool
approval_comments["gate1_design"]: str
approval_timestamps["gate1_design"]: str
```

### Gate 2: Analysis Approval (After Stage 7)

**Purpose**: Verify analysis integrity before decision.

**Approvers**: Statistics lead, experiment owner

**Checklist**:
- [ ] Primary analysis matches pre-registration
- [ ] Diagnostics passed or explained
- [ ] Robustness checks completed
- [ ] Guardrail status documented
- [ ] Effect size interpretation reasonable

**State Fields**:
```python
human_approvals["gate2_analysis"]: bool
approval_comments["gate2_analysis"]: str
approval_timestamps["gate2_analysis"]: str
```

### Gate 3: High-Risk Override (Any Stage)

**Purpose**: Additional approval for experiments with elevated risk.

**Triggers**:
- Revenue impact > $1M
- User experience changes affecting >10% of users
- Sensitive user segments (new users, high-value customers)
- Irreversible changes
- Regulatory implications

**Approvers**: Executive sponsor, legal (if applicable), risk team

**State Fields**:
```python
requires_high_risk_approval: bool
human_approvals["high_risk"]: bool
approval_comments["high_risk"]: str
```

---

## State Schema

```python
class ExperimentationState(TypedDict, total=False):
    """
    Complete state schema for the business experimentation workflow.
    Passed between all agents across all 9 stages.
    """
    
    # ===== Workflow Control =====
    workflow_stage: int              # 0-9
    agent_history: List[str]         # Agents invoked in order
    current_agent: str               # Currently processing agent
    iteration_count: int             # For iterative refinement
    errors: List[str]                # Accumulated errors
    
    # ===== Human Approval Gates =====
    human_approvals: Dict[str, bool]      # 'gate1_design', 'gate2_analysis', 'high_risk'
    approval_comments: Dict[str, str]     # Approver comments
    approval_timestamps: Dict[str, str]   # ISO timestamps
    requires_high_risk_approval: bool     # Whether Gate 3 needed
    
    # ===== Stage 0-1: Planner Decision Framing =====
    business_question: str
    business_goals: List[str]
    target_kpi: str
    guardrail_metrics: List[str]
    minimum_detectable_effect: float
    budget: float
    timeline_days: int
    constraints: Dict[str, Any]
    sla_requirements: Dict[str, Any]
    stakeholders: List[str]
    
    # ===== Planner Outputs =====
    decision_brief: Dict[str, Any]
    decision_rules: Dict[str, Any]
    stopping_rules: Dict[str, Any]
    paradigm: str                    # 'frequentist' or 'bayesian'
    experiment_id: str
    
    # ===== Stage 2: Causal Agent =====
    estimands: List[str]             # ['ATE', 'CATE', 'LATE']
    dag: Dict[str, Any]              # DAG structure
    identification_strategy: str     # 'randomized_ab', 'did', 'rdd', etc.
    randomization_unit: str          # 'user', 'session', 'store', 'geo'
    interference_assessment: Dict[str, Any]
    required_covariates: List[str]
    compliance_plan: Dict[str, Any]
    diagnostic_requirements: List[str]
    causal_assumptions: List[str]
    
    # ===== Stage 3-4: DoE Agent =====
    design_family: str               # 'simple_ab', 'factorial', 'cluster', etc.
    assignment_unit: str
    blocking_strategy: Dict[str, Any]
    allocation_ratios: Dict[str, float]
    sample_size_per_arm: int
    power: float
    variance_reduction_plan: Dict[str, Any]
    randomization_seed: int
    assignment_list: List[Dict[str, Any]]
    balance_diagnostics: Dict[str, Any]
    data_schema: Dict[str, Any]
    execution_schedule: Dict[str, Any]
    preexperiment_checks: Dict[str, bool]
    
    # ===== Stage 6: Monitoring Agent =====
    experiment_start_date: str
    experiment_end_date: str
    actual_sample_sizes: Dict[str, int]
    exposure_data: Any               # DataFrame or reference
    compliance_rate: float
    monitoring_alerts: List[Dict[str, Any]]
    guardrail_breaches: List[str]
    srm_detected: bool
    data_quality_score: float
    stop_recommendation: bool
    health_dashboard_url: str
    
    # ===== Stage 7: Inference Agent =====
    primary_estimate: float
    standard_error: float
    confidence_interval: Tuple[float, float]
    p_value: Optional[float]
    posterior_distribution: Optional[Dict[str, Any]]
    probability_exceeds_threshold: float
    effect_heterogeneity: Dict[str, Any]
    diagnostic_results: Dict[str, Any]
    robustness_checks: Dict[str, Any]
    guardrail_status: Dict[str, str]
    voi_analysis: Dict[str, Any]
    updated_priors: Dict[str, Any]
    
    # ===== Stage 8: Final Decision =====
    decision_recommendation: str     # 'ship', 'iterate', 'stop'
    decision_rationale: str
    rollout_plan: Dict[str, Any]
    expected_business_impact: Dict[str, float]
    risk_assessment: Dict[str, Any]
    
    # ===== Stage 9: Knowledge Base =====
    learnings: List[str]
    calibration_metrics: Dict[str, float]
    experiment_registry_entry: Dict[str, Any]
    relevant_past_experiments: List[Dict[str, Any]]
    recommended_priors: Dict[str, Any]
    design_recommendations: List[str]
    power_model_calibration: Dict[str, float]
    institutional_knowledge: Dict[str, Any]
    
    # ===== Reports and Artifacts =====
    analysis_report: str
    executive_summary: str
    reproducible_code: str
    visualizations: List[str]
```

---

## Agent Communication Flow

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         SUPERVISOR AGENT                                  │
│              (Orchestrates entire workflow, handles routing)              │
└───────────────────────────────────┬──────────────────────────────────────┘
                                    │
        ┌───────────────────────────┼───────────────────────────┐
        │                           │                           │
        ▼                           ▼                           ▼
┌───────────────┐         ┌─────────────────┐         ┌───────────────┐
│ KNOWLEDGE     │         │ PLANNER AGENT   │         │ MONITORING    │
│ BASE AGENT    │◄───────►│ (3 Modules)     │◄───────►│ AGENT         │
│ (Stage 9)     │         │ (Stage 0-1,5,8) │         │ (Stage 6)     │
└───────────────┘         └────────┬────────┘         └───────────────┘
        ▲                          │                          ▲
        │                          ▼                          │
        │                 ┌─────────────────┐                 │
        │                 │ CAUSAL AGENT    │                 │
        │                 │ (Stage 2)       │                 │
        │                 └────────┬────────┘                 │
        │                          │                          │
        │                          ▼                          │
        │                 ┌─────────────────┐                 │
        │                 │ DOE AGENT       │                 │
        │                 │ (Stage 3-4)     │                 │
        │                 └────────┬────────┘                 │
        │                          │                          │
        │               ══════════════════════                │
        │               ║ APPROVAL GATE 1  ║                  │
        │               ══════════════════════                │
        │                          │                          │
        │                          ├──────────────────────────┘
        │                          │
        │                          ▼
        │                 ┌─────────────────┐
        │                 │ INFERENCE AGENT │
        │                 │ (Stage 7)       │
        │                 └────────┬────────┘
        │                          │
        │               ══════════════════════
        │               ║ APPROVAL GATE 2  ║
        │               ══════════════════════
        │                          │
        └──────────────────────────┘
```

---

## Quality, Governance & Safeguards

### Pre-registration and Plan Locking
- Analysis plans locked before experiment starts (Stage 5)
- Immutable randomization seeds stored
- Strict separation between design and analysis phases
- All changes to pre-registered plan require justification

### Metric Definition Registry
- Version-controlled metric definitions
- Consistent calculation across experiments
- Historical comparability maintained

### Ethical and Safety Guardrails
- Harm thresholds for sensitive metrics
- Equity analyses for demographic segments
- Automatic rollback plans for critical guardrail breaches
- Human-in-the-loop approvals for high-risk experiments

### Statistical Safeguards
- Multiplicity corrections (Holm-Bonferroni, FDR)
- Alpha-spending for sequential tests
- Cluster-robust inference when appropriate
- Sensitivity analyses for key assumptions

### Interference Mitigation
- Cluster assignment when spillovers likely
- Exposure models for network effects
- Geo-based designs for market-level effects

### Compliance Monitoring
- ITT and CACE reporting
- Real-time compliance tracking
- Non-compliance mitigation strategies

---

## Error Handling & Recovery

Each agent implements error handling for:

| Error Type | Example | Recovery Strategy |
|------------|---------|-------------------|
| Invalid inputs | Missing business_question | User-friendly error, request input |
| Missing data | No historical baseline | Recommend pilot, adjust design |
| Failed assumptions | Parallel trends violated | Alternative identification strategy |
| Resource limitations | Budget too small for power | Sample size reduction, longer timeline |
| Guardrail breaches | Conversion drops 10% | Automatic stop, escalation |
| Timeout | Agent takes >5 minutes | Checkpoint state, resumption |
| Conflicting requirements | Ship fast + high power | Escalate to Supervisor for human decision |

**Escalation Hierarchy**:
1. **Minor issues** → Agent self-corrects
2. **Moderate issues** → Route back to previous agent for revision
3. **Critical issues** → Escalate to human via Supervisor

**Error State Tracking**:
```python
errors: List[str]  # Accumulated errors in state
# Example: ["DoE Agent: Insufficient sample size for 80% power"]
```

---

## Agent Success Metrics

### Supervisor Agent
- Workflow completion rate
- Average cycle time (idea → decision)
- Error escalation rate
- Human intervention frequency

### Planner Agent
- % experiments tied to clear business decisions
- Portfolio ROI improvement
- Governance adherence rate
- Decision rationale quality (human rating)

### Causal Agent
- % designs with credible identification
- Reduction in post-hoc disputes
- Assumption violation detection rate
- DAG validation success rate

### DoE Agent
- Achieved vs. planned power
- Balance success rate (% meeting thresholds)
- On-time execution rate
- Sample size efficiency

### Inference Agent
- Calibration of confidence intervals
- Reproducibility rate
- False positive/negative rates vs. plan
- Time-to-insight

### Monitoring Agent
- Guardrail breach detection accuracy
- Alert response time (<5 min for critical)
- SRM detection rate
- Dashboard uptime >99.9%

### Knowledge Base Agent
- Experiment discoverability time
- Prior calibration accuracy
- Design recommendation adoption rate
- Power model RMSE improvement

---

## Usage Examples

### Initial Setup
```
"Have the **Planner Agent** extract the decision context from this business proposal"
"Ask the **Planner** to define the minimum detectable effect for a 5% revenue lift"
"Set up decision thresholds: ship if we're 90% confident the effect exceeds 2%"
```

### Causal Modeling
```
"Have the **Causal Agent** construct a DAG for this pricing experiment"
"Ask the **Causal Agent** to identify potential spillover effects"
"What identification strategy does the **Causal Agent** recommend for this geo test?"
```

### Experimental Design
```
"Have the **DoE Agent** design a factorial experiment for these three features"
"Calculate sample size for 80% power to detect a 3% lift with 5% baseline"
"Set up stratified randomization by customer segment and region"
"Generate the randomization assignment with a fixed seed for reproducibility"
```

### Monitoring
```
"Start the **Monitoring Agent** for experiment XYZ"
"Alert me if the abandonment rate guardrail is breached"
"Show the real-time health dashboard"
"Check for Sample Ratio Mismatch"
```

### Analysis
```
"Have the **Inference Agent** run the primary ITT analysis with covariate adjustment"
"Perform sensitivity analysis: what if we lose 10% to non-compliance?"
"Check for heterogeneous treatment effects across customer segments"
"Calculate the probability we exceed the 2% MDE threshold"
```

### Decision Support
```
"Ask the **Planner** to recommend ship/no-ship based on results"
"Perform a VOI analysis: is it worth running for 2 more weeks?"
"What's the expected revenue impact if we ship to 100% of users?"
"Generate an executive summary for the business stakeholder meeting"
```

### Knowledge Base
```
"Ask the **Knowledge Base Agent** for similar pricing experiments"
"What's the typical effect size for email subject line tests?"
"Recommend a design based on our past A/B tests"
"Update priors after this experiment completes"
```

### Approval Gates
```
"Submit experiment design for Gate 1 approval"
"Who needs to approve this high-risk experiment?"
"Show approval checklist for analysis review"
```

---

## Extension Points

### New Agents
- **Ethics Agent**: Fairness, bias, and equity monitoring
- **Cost Optimization Agent**: Resource allocation and budget management
- **Portfolio Manager**: Cross-experiment coordination
- **Domain Expert Agent**: Industry-specific guidance (e-commerce, healthcare, etc.)

### New Tools
- **Experiment platforms**: Integration with Optimizely, LaunchDarkly, etc.
- **Data connectors**: SQL, BigQuery, Snowflake, etc.
- **Alerting systems**: PagerDuty, Slack, email
- **Dashboarding**: Grafana, Tableau, custom dashboards

### New Statistical Methods
- **Advanced causal inference**: Synthetic difference-in-differences, matrix completion
- **Adaptive designs**: Multi-armed bandits, contextual bandits
- **Survival analysis**: For time-to-event outcomes
- **Bayesian optimization**: For continuous feature spaces

### Industry-Specific Templates
- **E-commerce**: Pricing tests, recommendation engines, checkout flows
- **SaaS**: Onboarding, feature adoption, churn reduction
- **Marketing**: Campaign effectiveness, channel attribution, creative testing
- **Healthcare**: Treatment protocols, patient adherence, cost-effectiveness

### Human-in-the-Loop Enhancements
- Approval workflows with role-based access
- Collaborative DAG editing interfaces
- Interactive simulation tuning
- Real-time decision dashboards

---

## Testing Strategy

### Agent-Level Testing
Each agent should have:
- **Unit tests**: Core logic (e.g., DAG construction, power calculations)
- **Integration tests**: Agent interactions with mock states
- **Validation tests**: Output schema compliance
- **Statistical correctness**: Compare against known ground truth

### System-Level Testing
- **End-to-end tests**: Full workflow with synthetic data
- **A/A tests**: Validate false positive rates match alpha
- **Simulation validation**: Known effect sizes recovered correctly
- **Stress tests**: High load, edge cases, malformed inputs
- **Regression tests**: Ensure updates don't break existing workflows

### Continuous Validation
- **Calibration monitoring**: Are 95% CIs actually covering 95%?
- **Power validation**: Are we achieving designed power in practice?
- **Experiment QA**: Random audits of running experiments
- **User feedback**: Track business stakeholder satisfaction

---

## Implementation Files

```
src/
├── agents/
│   ├── __init__.py
│   ├── supervisor_agent.py        # Workflow orchestration
│   ├── planner_agent.py           # 3 modules: DecisionFraming, Governance, Decision
│   ├── causal_agent.py            # DAG, identification, assumptions
│   ├── doe_agent.py               # Design, power, randomization
│   ├── inference_agent.py         # Analysis, diagnostics, decision support
│   ├── monitoring_agent.py        # Real-time monitoring, guardrails
│   └── knowledge_base_agent.py    # Registry, priors, learning
├── graph/
│   ├── __init__.py
│   └── state.py                   # ExperimentationState TypedDict
├── tools/
│   ├── __init__.py
│   ├── statistical_tools.py       # Power calc, hypothesis tests
│   ├── data_tools.py              # Data connectors, quality checks
│   └── visualization_tools.py     # Charts, dashboards
└── main.py                        # ExperimentationSystem entry point
```

---

## Agent Customization

Each agent can be customized with:

| Parameter | Description | Example |
|-----------|-------------|---------|
| `temperature` | Creativity vs. determinism | 0.0 for DoE, 0.7 for Planner ideation |
| `model` | LLM to use | gpt-4, claude-3-opus, etc. |
| `tools` | Domain-specific tools | SQL connector, BI API |
| `prompts` | Custom system prompts | Industry-specific |
| `knowledge_base` | Connected data sources | Company experiment history |

---

**This document serves as the complete specification for spec-driven development of the multi-agent experimentation system.**
