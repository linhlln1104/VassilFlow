/**
 * About VassilFlow markdown content. Inlined to avoid raw-loader dependency
 * (Turbopack cannot resolve raw-loader for .md imports).
 */
import { APP_VERSION } from "@/version";

export const aboutMarkdown = `# [About VassilFlow ${APP_VERSION}](https://github.com/linhlln1104/VassilFlow)

> **Hand over the work. Keep the final say.**

**VassilFlow** is an open-source workspace for AI agents. Tell it the result you want: agents work out the steps, do them with their own files and tools, and show you what they did. It runs on your own machine, with the model you choose.

---

## Core Features

* **Skills and tools**: Teach agents how you work, and connect the tools they need.
* **Sub-agents**: Split a long task into parts and join the results.
* **Isolated workspaces**: Every chat has its own files, and commands run in a sandbox.
* **Long conversations**: Older messages are summarized, so the agent keeps the thread.
* **Memory**: What you told it before can carry over to the next chat.
* **Your control**: See each step, ask for approval before risky tools run, and check the token usage.

---

## GitHub Repository

Explore VassilFlow on GitHub: [github.com/linhlln1104/VassilFlow](https://github.com/linhlln1104/VassilFlow)

## Support

For questions, bugs, or product notes, open an issue in the VassilFlow repository.

---

## License

VassilFlow is open source and distributed under the **MIT License**.

---

## Acknowledgments

VassilFlow builds on proven open-source frameworks while providing its own harness contracts, runtime paths, and product experience.

### Core Frameworks
- **[LangChain](https://github.com/langchain-ai/langchain)**: Framework support for LLM interactions and chains.
- **[LangGraph](https://github.com/langchain-ai/langgraph)**: Stateful multi-agent orchestration.
- **[Next.js](https://nextjs.org/)**: Web application framework for the product surface.
`;
