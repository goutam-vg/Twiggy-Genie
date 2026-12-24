import { forwardRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Send, Square } from "lucide-react";

interface MessageInputProps {
  disabled: boolean;
  isStreaming: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
}

export const MessageInput = forwardRef<HTMLTextAreaElement, MessageInputProps>(
  function MessageInput({ disabled, isStreaming, onSend, onStop }, ref) {
    const [text, setText] = useState("");

    const submit = () => {
      const cleaned = text.trim();
      if (!cleaned || disabled || isStreaming) return;
      setText("");
      onSend(cleaned);
    };

    const handleSubmit = (e: FormEvent) => {
      e.preventDefault();
      submit();
    };

    const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        submit();
      }
    };

    return (
      <form
        onSubmit={handleSubmit}
        className="flex items-end gap-2 rounded-2xl border border-stone-300 bg-white p-2 shadow-xs focus-within:border-[#E85D04]"
      >
        <textarea
          ref={ref}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          aria-label="Message Genie"
          data-testid="genie-chat-input"
          placeholder="Ask Genie to find dishes, edit your cart, or track an order..."
          className="max-h-32 flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none"
        />

        {isStreaming ? (
          <button
            type="button"
            onClick={onStop}
            data-testid="genie-stop-btn"
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-xl bg-rose-600 px-3.5 text-xs font-semibold text-white hover:bg-rose-700"
          >
            <Square className="h-3.5 w-3.5 fill-current" />
            Stop
          </button>
        ) : (
          <button
            type="submit"
            disabled={!text.trim() || disabled}
            data-testid="genie-send-btn"
            aria-label="Send message"
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-xl bg-[#E85D04] px-4 text-xs font-semibold text-white transition hover:bg-[#D9480F] disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" />
            Send
          </button>
        )}
      </form>
    );
  },
);
