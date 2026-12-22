import type { ModelControlScope } from "./control";

/**
 * Copy for choosing a model from chat text ("use X for this"). It lives
 * beside the model-control hook instead of in the translation dictionaries
 * because the hook and both chat pages read it outside a render.
 */
export type ModelControlCopy = {
  scopeChoices: Record<ModelControlScope, string>;
  scopeSummaries: Record<ModelControlScope, string>;
  title: string;
  scopeQuestion: string;
  unavailable: (query: string) => string;
  ambiguous: (query: string) => string;
  waitsForChoice: string;
  cancel: string;
  stillUnclear: string;
  checkFailed: string;
  subtasksDisabled: string;
  saveDefaultFailed: string;
  taskMissing: string;
  defaultSaved: string;
};

const en: ModelControlCopy = {
  scopeChoices: {
    task: "Delegate this task",
    turn: "Main task, this turn",
    conversation: "Conversation default",
  },
  scopeSummaries: {
    task: "This subtask",
    turn: "This turn only",
    conversation: "Conversation default",
  },
  title: "Choose a model",
  scopeQuestion: "Where should this choice apply?",
  unavailable: (query) =>
    `No available model matches “${query}”. Enter a configured name, or cancel.`,
  ambiguous: (query) => `Which configured model do you mean by “${query}”?`,
  waitsForChoice:
    "Execution waits for your choice. Other conversations are unchanged.",
  cancel: "Cancel this operation",
  stillUnclear: "The model is still unclear. Please rephrase.",
  checkFailed: "Unable to check the model selection. Please retry.",
  subtasksDisabled: "Subtasks are disabled. Enable Ultra mode first.",
  saveDefaultFailed:
    "Unable to save this conversation's default model. Check browser storage permissions.",
  taskMissing: "Please include the task to run with this model.",
  defaultSaved: "Conversation default model saved.",
};

const zh: ModelControlCopy = {
  scopeChoices: {
    task: "只交给子任务",
    turn: "主任务仅这次",
    conversation: "以后这个对话都用",
  },
  scopeSummaries: {
    task: "本次子任务",
    turn: "仅本次主任务",
    conversation: "本对话默认模型",
  },
  title: "选择这次使用的模型",
  scopeQuestion: "这次选择要用于哪里？",
  unavailable: (query) =>
    `没有可用模型与“${query}”对应。请输入已配置的模型名称，或取消。`,
  ambiguous: (query) => `“${query}”对应多个配置，你指的是哪一个？`,
  waitsForChoice: "只在你选定后执行；不会自动更改其他会话。",
  cancel: "取消这次操作",
  stillUnclear: "还无法确定模型，请换一个说法。",
  checkFailed: "无法确认模型选择，请稍后再试。",
  subtasksDisabled: "当前未启用子任务，请先启用 Ultra 模式。",
  saveDefaultFailed: "无法在浏览器保存本对话的默认模型，请检查存储权限。",
  taskMissing: "请补充这次需要处理的任务。",
  defaultSaved: "已设置本对话的默认模型。",
};

const vi: ModelControlCopy = {
  scopeChoices: {
    task: "Chỉ giao cho tác vụ con",
    turn: "Tác vụ chính, chỉ lượt này",
    conversation: "Mặc định cho cuộc trò chuyện",
  },
  scopeSummaries: {
    task: "Tác vụ con này",
    turn: "Chỉ lượt này",
    conversation: "Mặc định của cuộc trò chuyện",
  },
  title: "Chọn mô hình",
  scopeQuestion: "Lựa chọn này áp dụng cho đâu?",
  unavailable: (query) =>
    `Không có mô hình khả dụng nào khớp với “${query}”. Nhập tên mô hình đã cấu hình, hoặc hủy.`,
  ambiguous: (query) =>
    `“${query}” khớp với nhiều cấu hình. Bạn muốn dùng mô hình nào?`,
  waitsForChoice:
    "Chỉ thực thi sau khi bạn chọn. Các cuộc trò chuyện khác không bị thay đổi.",
  cancel: "Hủy thao tác này",
  stillUnclear: "Vẫn chưa xác định được mô hình. Vui lòng diễn đạt lại.",
  checkFailed: "Không thể kiểm tra lựa chọn mô hình. Vui lòng thử lại.",
  subtasksDisabled: "Tác vụ con đang tắt. Hãy bật chế độ Ultra trước.",
  saveDefaultFailed:
    "Không thể lưu mô hình mặc định của cuộc trò chuyện này. Hãy kiểm tra quyền lưu trữ của trình duyệt.",
  taskMissing: "Hãy nhập tác vụ cần chạy với mô hình này.",
  defaultSaved: "Đã lưu mô hình mặc định cho cuộc trò chuyện.",
};

export function modelControlCopy(locale: string): ModelControlCopy {
  const lower = locale.toLowerCase();
  if (lower.startsWith("zh")) return zh;
  if (lower.startsWith("vi")) return vi;
  return en;
}
