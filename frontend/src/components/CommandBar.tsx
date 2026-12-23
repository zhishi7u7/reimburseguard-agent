import {useState} from "react";
import {RefreshCw, RotateCcw, Send, ShieldQuestion} from "lucide-react";
import {Button} from "./Button";

type Props = {
  disabled?: boolean;
  onRun(message?: string): void;
  onExplain(): void;
  onRestart(): void;
};

export function CommandBar({disabled = false, onRun, onExplain, onRestart}: Props) {
  const [text, setText] = useState("");

  const submit = () => {
    const value = text.trim();
    if (!value) return;
    setText("");
    onRun(value);
  };

  return (
    <div className="command-bar" aria-label="Agent 快捷指令">
      <div className="command-chips">
        <button disabled={disabled} type="button" onClick={() => onRun()}>
          <RefreshCw size={14} aria-hidden="true" />
          重新判断
        </button>
        <button
          disabled={disabled}
          type="button"
          onClick={onExplain}
        >
          <ShieldQuestion size={14} aria-hidden="true" />
          解释一下为什么拦截
        </button>
        <button disabled={disabled} type="button" onClick={onRestart}>
          <RotateCcw size={14} aria-hidden="true" />
          重新开始对话
        </button>
      </div>
      <div className="command-input">
        <input
          disabled={disabled}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              submit();
            }
          }}
          placeholder="告诉 Agent 你想关注什么"
        />
        <Button disabled={disabled || !text.trim()} icon={<Send size={15} />} onClick={submit} variant="ghost">
          发送
        </Button>
      </div>
    </div>
  );
}
