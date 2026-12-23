import {AgentAvatar} from "./AgentAvatar";

export type StepItem = {
  id: string;
  label: string;
  description?: string;
};

type Props = {
  steps: StepItem[];
  current: string;
  completed: string[];
  agentActiveStepId?: string;
  onChange(stepId: string): void;
};

export function Stepper({steps, current, completed, agentActiveStepId, onChange}: Props) {
  const completedSet = new Set(completed);
  const currentIndex = steps.findIndex((step) => step.id === current);

  return (
    <nav className="stepper" aria-label="票据处理步骤">
      {steps.map((step, index) => {
        const isCurrent = step.id === current;
        const isCompleted = completedSet.has(step.id);
        const isFuture = index > currentIndex && !isCompleted;
        const isAgentActive = step.id === agentActiveStepId;
        return (
          <button
            className={`step ${isCurrent ? "is-current" : ""} ${isCompleted ? "is-complete" : ""} ${isAgentActive ? "is-agent-active" : ""}`}
            disabled={isFuture}
            key={step.id}
            onClick={() => {
              if (!isFuture) onChange(step.id);
            }}
            type="button"
          >
            {isAgentActive ? (
              <AgentAvatar compact status="thinking" label="Agent 正在处理此步骤" />
            ) : (
              <span className="step-index">{index + 1}</span>
            )}
            <span>
              <strong>{step.label}</strong>
              {step.description && <small>{step.description}</small>}
            </span>
          </button>
        );
      })}
    </nav>
  );
}
