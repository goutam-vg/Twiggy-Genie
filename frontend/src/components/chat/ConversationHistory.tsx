import { MessageSquare, Plus, Trash2 } from "lucide-react";
import { useGenie } from "../../context/GenieContext";
import { formatTimeShort } from "../../utils/format";

export function ConversationHistory({ onSelectDone }: { onSelectDone?: () => void }) {
  const {
    conversations,
    conversationsLoading,
    activeConversationId,
    startNewConversation,
    selectConversation,
    deleteConversation,
  } = useGenie();

  return (
    <aside
      data-testid="conversation-history-panel"
      className="flex h-full flex-col rounded-2xl border border-stone-200 bg-white shadow-sm"
    >
      <div className="flex items-center justify-between border-b border-stone-100 px-4 py-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-stone-500">
          Conversations
        </h2>
        <button
          type="button"
          data-testid="new-conversation-btn"
          onClick={() => {
            startNewConversation();
            onSelectDone?.();
          }}
          className="inline-flex items-center gap-1 rounded-lg bg-[#FFF1E6] px-2.5 py-1 text-xs font-semibold text-[#C2410C] hover:bg-orange-100"
        >
          <Plus className="h-3.5 w-3.5" />
          New
        </button>
      </div>

      <div className="flex-1 space-y-1.5 overflow-y-auto p-3">
        {conversationsLoading && conversations.length === 0 ? (
          <p className="p-2 text-xs text-stone-400">Loading history...</p>
        ) : conversations.length === 0 ? (
          <div className="rounded-xl border border-dashed border-stone-200 p-4 text-center text-xs text-stone-500">
            No saved chats yet. Start by asking Genie!
          </div>
        ) : (
          conversations.map((conv) => {
            const active = conv.id === activeConversationId;
            return (
              <div
                key={conv.id}
                data-testid={`conversation-item-${conv.id}`}
                className={`group flex items-center justify-between gap-2 rounded-xl border p-2.5 text-left text-xs transition ${
                  active
                    ? "border-[#E85D04] bg-[#FFF8F3]"
                    : "border-transparent hover:border-stone-200 hover:bg-stone-50"
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    void selectConversation(conv.id);
                    onSelectDone?.();
                  }}
                  className="min-w-0 flex-1 text-left"
                >
                  <div className="flex items-center gap-1.5 font-semibold text-stone-800">
                    <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#E85D04]" />
                    <span className="truncate">{conv.title || "Untitled Order"}</span>
                  </div>
                  <div className="mt-0.5 flex items-center gap-2 text-[10px] text-stone-400">
                    <span>{conv.message_count} msgs</span>
                    <span>•</span>
                    <span>{formatTimeShort(conv.updated_at)}</span>
                  </div>
                </button>

                <button
                  type="button"
                  aria-label={`Delete conversation ${conv.title || conv.id}`}
                  data-testid={`delete-conversation-${conv.id}`}
                  onClick={() => void deleteConversation(conv.id)}
                  className="rounded-lg p-1 text-stone-400 opacity-80 hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
