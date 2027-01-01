import {
  CompassIcon,
  GraduationCapIcon,
  ImageIcon,
  MicroscopeIcon,
  PenLineIcon,
  ShapesIcon,
  SparklesIcon,
  VideoIcon,
} from "lucide-react";

import { bundledCopy } from "@/core/extensions/documentation";

import type { Translations } from "./types";

export const enUS: Translations = {
  sharing: {
    title: "Share conversation",
    description:
      "Anyone with the link can view this snapshot without signing in.",
    scope:
      "Includes visible conversation steps and presented output files. Later changes stay private. Revoke a link to stop future access; copies already downloaded or forked remain with their recipients.",
    expiry: "Link expires after",
    hour: "1 hour",
    day: "1 day",
    week: "7 days",
    month: "30 days",
    create: "Create snapshot link",
    working: "Working…",
    link: "Share link",
    copy: "Copy link",
    copied: "Copied",
    links: "Created links",
    noLinks: "No share links yet.",
    revoke: "Revoke",
    revoked: "Revoked",
    expired: "Expired",
    expires: "Expires",
    loading: "Loading…",
    failed: "Unable to complete this request. Try again.",
    unavailable: "Sharing is unavailable on this server.",
    conflict:
      "Finish the current turn before sharing. If it is already finished, refresh or revoke an older link and try again.",
    tooLarge:
      "This conversation or its artifacts exceed the sharing size limit.",
    readOnly: "Read-only snapshot",
    fork: "Continue in my workspace",
    forking: "Copying…",
    missing: "This share link has expired, was revoked, or is unavailable.",
    retry: "Retry",
    artifacts: "Artifacts",
    download: "Download",
    preview: "Preview",
    close: "Close preview",
    you: "User",
    assistant: "Assistant",
    tool: "Tool result",
    noPreview: "Download this file to open it.",
    previewNote:
      "Static preview. Interactive content may require downloading the file.",
    previewLimited:
      "Preview shows the first 512 KiB. Download for the complete file.",
  },
  usage: {
    title: "Token usage",
    description: "View input, output and cache-hit token usage.",
    reportingNote:
      "Recorded provider usage; active runs and missing provider reports may be incomplete. Cache hits are included in input tokens.",
    period: "Usage period",
    last7Days: "Last 7 days",
    last30Days: "Last 30 days",
    refresh: "Refresh",
    tokens: "Total tokens",
    runs: "Runs",
    inputTokens: "Input tokens",
    outputTokens: "Output tokens",
    cachedTokens: "Cache-hit input tokens",
    daily: "Daily token usage",
    dailyDetails: "View daily details",
    models: "Usage by model",
    noUsage: "No usage recorded in this period.",
    unknown: "Unknown",
    timezoneNote: "Daily totals use your browser’s local time zone.",
    date: "Date",
    model: "Model",
    noModels: "No model usage recorded in this period.",
    outcomes: "Pass rate by model",
    outcomesHint:
      "From VassilFlow's own checks, not from what the model reported. A run passes only when tests passed after its last change, and it can fail without tests, so the rate covers checked runs only. Compare models on similar work. Reviews come from the work board.",
    noOutcomes: "No finished runs in this period.",
    passRate: "Pass rate",
    passed: "Passed",
    failed: "Failed",
    incomplete: "Incomplete",
    unchecked: "Not checked",
    approvalRate: "Reviews approved",
    noRuns: "No runs match this filter.",
    recentRuns: "Recent runs",
    recentRunsHint:
      "All dates, newest first. Independent of the usage period above.",
    status: "Run status",
    allStatuses: "All statuses",
    pending: "Queued",
    running: "Running",
    waitingForInput: "Waiting for input",
    success: "Completed",
    error: "Failed",
    timeout: "Timed out",
    interrupted: "Interrupted",
    cancelled: "Cancelled",
    unknownStatus: "Other status",
    previous: "Previous page",
    next: "Next page",
    page: (page) => `Page ${page}`,
    started: "Started",
    duration: "Duration",
    conversation: "Conversation",
    untitled: "Untitled conversation",
    details: "Error details",
    loadFailed: "Usage data could not be loaded. Try again.",
    retry: "Retry",
    forbidden: "You do not have permission to view usage and runs.",
    unavailable: "Usage reporting is unavailable on this server.",
    databaseRequired:
      "Usage reporting is unavailable. It requires a SQLite or PostgreSQL database. Contact your administrator if the problem persists.",
    staticUnavailable: "Usage reporting is not available in the static demo.",
    loading: "Loading usage…",
  },
  // Locale meta
  locale: {
    localName: "English",
  },

  extensions: {
    title: "Extensions",
    navigation: "Extensions",
    search: "Search extensions by name or purpose",
    loading: "Loading extensions…",
    pageLoading: "Loading extension…",
    unavailable: "Extensions unavailable.",
    retry: "Retry",
    reload: "Reload",
    reloadAll: "Reload extensions (refresh page)",
    all: "All extensions",
    notInstalled: "This extension is not installed.",
    enabledManaged: "Enabled · Managed by your administrator",
    disabledManaged: "Disabled · Managed by your administrator",
    deploymentHint:
      "Interface and browser features update on manual reload. Installation, activation and configuration are managed through deployment configuration or the CLI.",
    moduleUnavailable: "Page module unavailable",
    noResults: "No matching extensions.",
    catalogEntry: "Catalog extension",
    catalogHint:
      "This entry comes from the repository extension catalog. Ask your deployment administrator to confirm its installation and activation status.",
    installationGuide: "Installation guide",
    detail: {
      guide: "Read the guide",
      gettingStarted: "Get started",
      requirements: "Before you start",
      loaded: "Loaded",
      loadedHint:
        "This extension is loaded. Follow the usage instructions to get started.",
      tools: "Registered tools",
      pages: "Workspace pages",
      management: "Usage & management",
      readyHint:
        "Your administrator has enabled this extension. It is ready to use.",
      disabledHint:
        "This extension is disabled. Ask your administrator to enable it.",
      failedHint:
        "The extension page could not load. Refresh extensions to try again.",
      noPageHint:
        "This extension has no standalone page. Check the guide for how to use it in conversations or tasks.",
      guideHint:
        "Read the guide to explore what this extension adds to VassilFlow and how to use it.",
      technicalDetails: "Technical details",
      category: "Category",
      package: "Package",
      namespace: "Extension ID",
      refresh: "Refresh extensions",
      refreshHint:
        "Refresh the page after your administrator updates an extension.",
    },
    directory: {
      allCategories: "All categories",
      installed: "Installed",
      installedTitle: "Installed in this workspace",
      installedHint:
        "Installed in this deployment by your administrator, including enabled, disabled and failed extensions.",
      installedEmpty:
        "No extensions are installed in this deployment yet. Browse the catalog below or ask your administrator to configure one.",
      installedFilteredEmpty: "No installed extensions match this filter.",
      catalogTitle: "Available catalog",
      catalogHint:
        "Repository extensions grouped by scenario. Ask your administrator to install and enable them.",
      examplesTitle: "Developer & demo examples",
      examplesHint:
        "Reference packages and synthetic demos for extension authors, not connected to production data.",
      openAction: "Open",
      categories: {
        orchestration: "Orchestration",
        knowledge: "Knowledge & retrieval",
        workspace: "Workspace & content",
        governance: "Runtime & governance",
        examples: "Examples",
        other: "Other",
      },
      hints: {
        orchestration: "Multi-agent collaboration and inspectable workflows",
        knowledge: "External knowledge bases, spaces and document ingestion",
        workspace:
          "File previews, conversation search, bookmarks, writing and labeling tools",
        governance:
          "Run postmortems, context pruning, content screening and skill governance",
        other: "Extensions without a declared category",
      },
    },
    catalog: {
      officePreview: bundledCopy(
        "vassilflow-extension-office-preview",
        "en-US",
      ),
      workspaceSearch: bundledCopy(
        "vassilflow-extension-workspace-search",
        "en-US",
      ),
      agentTeams: bundledCopy("vassilflow-extension-agent-teams", "en-US"),
      bookmarks: bundledCopy("vassilflow-extension-bookmarks", "en-US"),
      context: bundledCopy("vassilflow-extension-jev-context", "en-US"),
      classify: bundledCopy("vassilflow-extension-jev-classify", "en-US"),
      screening: bundledCopy("vassilflow-extension-jev-screening", "en-US"),
      workflows: bundledCopy("vassilflow-extension-workflows", "en-US"),
      reportSections: bundledCopy(
        "vassilflow-extension-report-sections",
        "en-US",
      ),
      retrieval: bundledCopy("vassilflow-extension-retrieval", "en-US"),
      knowledge: bundledCopy("vassilflow-extension-knowledge", "en-US"),
      knowledgeManagement: bundledCopy(
        "vassilflow-extension-knowledge-management",
        "en-US",
      ),
      knowledgePlatform: bundledCopy(
        "vassilflow-extension-knowledge-platform",
        "en-US",
      ),
      knowledgeCenter: bundledCopy(
        "vassilflow-extension-knowledge-center",
        "en-US",
      ),
      skillEvolution: bundledCopy(
        "vassilflow-extension-skill-evolution",
        "en-US",
      ),
      lightrag: bundledCopy("vassilflow-extension-lightrag", "en-US"),
      runPostmortem: bundledCopy(
        "vassilflow-extension-run-postmortem",
        "en-US",
      ),
      weknora: bundledCopy("vassilflow-extension-weknora", "en-US"),
      example: bundledCopy("vassilflow-extension-example", "en-US"),
    },
    pageUnavailable: "Extension page unavailable",
    pageUnavailableHint:
      "This page is not registered, or its plugin is disabled or unavailable.",
    viewAll: "View extensions",
    viewFailed: "Plugin view unavailable. Reload to retry.",
    actionFailed: "Extension action unavailable. Try again.",
    view: (name) => `View ${name}`,
    open: (name) => `Open ${name}`,
  },

  capabilities: {
    toolsAndIntegrations: "Tools & integrations",
    mcpConnections: {
      title: "My MCP connections",
      action: (action, name) => `${action} ${name}`,
      disconnect: "Disconnect",
      reconnect: "Reconnect",
      actionFailed: "Could not change the connection. Try again.",
      loadFailed: "Could not load your MCP connections.",
      status: {
        disconnected: "Not connected",
        connected: "Connected",
        reconnect_required: "Reconnect to use this server.",
        removed: "User authorization is no longer enabled for this server.",
        unavailable: "Connection unavailable. Contact your administrator.",
      },
    },
    icon: {
      title: "Plugin icon",
      upload: "Upload plugin icon",
      change: "Choose image",
      reset: "Restore default",
      hint: "PNG, JPG or WebP · up to 2 MB. Changes take effect when you save.",
      singleServer: "Upload an icon when adding one plugin at a time.",
      errors: {
        type: "Choose a PNG, JPG or WebP image.",
        size: "The image must be 2 MB or smaller.",
        invalid:
          "Cannot read this image. Choose a valid image up to 16 megapixels.",
      },
    },
    directory: {
      categories: {
        office: "Office & collaboration",
        knowledge: "Documents & knowledge",
        research: "Search & research",
        business: "Business & data",
        development: "Development & operations",
        custom: "Custom plugins",
      },
      hints: {
        office: "Keep your team in sync",
        knowledge: "Make company knowledge accessible",
        research: "Find sources and turn them into insights",
        business: "Bring business context to every decision",
        development: "Connect the tools your team builds with",
        custom: "Your configured MCP servers",
      },
      connected: "Connected",
      native: "Built-in support",
      guide: "Setup guide",
      candidate: "Suggested",
      view: "View",
      allCategories: "All categories",
      source: "Open setup documentation",
      setup: "How to connect",
      notice:
        "Discover integrations for your team. Connect accounts and configure access when you need them.",
      configured: "Configured",
      nativeHint: "Supported by VassilFlow · requires deployment configuration",
      guideHint: "Setup reference · not connected",
      unknownStatus: "Status unavailable",
      notConnected: "Not connected",
    },
    integrationSkills: "From plugins",
    sharedSkills: "Shared skills",
    title: "Capability Center",
    description: "Add tools and skills that help VassilFlow work your way.",
    plugins: "Plugins",
    skills: "Skills",
    searchPlugins: "Search plugins by name or purpose",
    searchSkills: "Search skills by name or purpose",
    allPlugins: "All plugins",
    installed: "Installed",
    enabled: "Enabled",
    disabled: "Disabled",
    configure: "Configure",
    details: "View details",
    addPlugin: "Add MCP plugin",
    builtin: "Built-in",
    community: "Community",
    custom: "My skills",
    allSkills: "All skills",
    availablePlugins: "Available plugins",
    availableSkills: "Available skills",
    pluginHint:
      "Connect your everyday apps so your agent can access information and get work done.",
    skillHint:
      "Turn useful methods into skills, ready to use in any conversation.",
    noResults: "No matches found",
    larkName: "Lark / Feishu",
    larkDescription:
      "Work with documents, messages, calendars, and multidimensional tables in your conversations.",
    larkTag: "Collaboration",
    connect: "Connect",
    notInstalled: "Not installed",
    mcpDescription: "Let your agent use the tools provided by this plugin.",
    mcpLabel: "MCP plugin",
    pluginSettings: "Plugin settings",
    communityTitle: "Bring a skill from the community",
    communityDescription:
      "Import a .skill file to manage and use it under My skills.",
    skillEnabled: "Enable skill",
    manage: "Manage",
  },

  // Common
  common: {
    home: "Home",
    settings: "Settings",
    delete: "Delete",
    edit: "Edit",
    rename: "Rename",
    renameFailed: "Failed to rename thread.",
    share: "Share",
    openInNewWindow: "Open in new window",
    close: "Close",
    more: "More",
    search: "Search",
    loadMore: "Load more",
    scrollToBottom: "Scroll to bottom",
    showingOf: (loaded, total) => `Showing ${loaded} of ${total}`,
    download: "Download",
    thinking: "Thinking",
    artifacts: "Artifacts",
    public: "Public",
    custom: "Custom",
    notAvailableInDemoMode: "Not available in demo mode",
    loading: "Loading...",
    error: "Error:",
    version: "Version",
    lastUpdated: "Last updated",
    code: "Code",
    preview: "Preview",
    cancel: "Cancel",
    save: "Save",
    install: "Install",
    create: "Create",
    import: "Import",
    export: "Export",
    exportAsMarkdown: "Export as Markdown",
    exportAsJSON: "Export as JSON",
    exportSuccess: "Conversation exported",
    exportFailed: "Failed to export conversation.",
    regenerate: "Regenerate",
    editAndRerun: "Edit and rerun",
    updateAndRerun: "Update and rerun",
    editRerunWarning:
      "Rerunning restores conversation state only. Files, memory, and external actions are not undone.",
    branch: "Branch conversation",
    showArtifacts: "Show artifacts of this conversation",
    browser: "Browser",
    showBrowser: "Open browser panel",
  },

  browserStream: {
    connecting: "Connecting…",
    disconnected: "Disconnected",
    handshakeTimeout:
      "Live browser connection timed out. Check your network or proxy, then turn Live off and on to retry.",
    connectionFailed:
      "Live browser connection failed or closed. Check your connection and access permissions, then turn Live off and on to retry.",
  },

  skillUsage: {
    used: "Skills used",
    title: "Skills",
    name: "Name",
    description: "Description",
    builtIn: "Built-in",
    custom: "Custom",
    integration: "Integration",
    legacy: "Legacy",
    copy: "Copy skill snapshot",
    partial:
      "This is a partial snapshot of the skill instructions loaded during this run.",
  },

  runDuration: {
    reasoning: "Reasoning",
    working: "Working…",
    completedIn: (duration) => `Took ${duration}`,
    description:
      "Total task time, including model reasoning, tool calls, and waiting.",
    lessThanSecond: "<1s",
    hours: (value) => `${value}h`,
    minutes: (value) => `${value}m`,
    seconds: (value) => `${value}s`,
    separator: " ",
  },

  // Home
  home: {
    docs: "Docs",
    blog: "Blog",
    searchDocs: "Search docs…",
    searchDocsLabel: "Search documentation",
    searchNoResults: "No results. Try fewer or different words.",
    searchLoadFailed: "Search is unavailable right now.",
    searchLoading: "Loading…",
  },

  // Welcome
  welcome: {
    greeting: "What should we get done?",
    description:
      "Tell VassilFlow the result you want. It works out the steps, does them, and shows you what it did. You keep the final say.",

    createYourOwnSkill: "Create Your Own Skill",
    createYourOwnSkillDescription:
      "Teach VassilFlow the way you work. Explain it once, and your agents can use it from then on.",
  },

  // Clipboard
  clipboard: {
    copyToClipboard: "Copy to clipboard",
    copiedToClipboard: "Copied to clipboard",
    failedToCopyToClipboard: "Failed to copy to clipboard",
    linkCopied: "Link copied to clipboard",
  },

  artifactSelection: {
    rewrite: "Rewrite selection",
    instructions:
      "Describe the change, then choose Rewrite selection. To ask a regular question, use Send.",
    exactRequired: "Switch to source to select an exact range for rewriting.",
    review: "Review replacement",
    original: "Selected passage",
    replacement: "Replacement",
    apply: "Apply to draft",
    applied: "Selection replaced in the draft. Review and save the artifact.",
    changed: "The file or draft changed. Select the passage again.",
    limit: "Select up to 12,000 characters.",
  },

  artifactEditing: {
    unsaved: "Unsaved",
    saving: "Saving...",
    saved: "Artifact saved",
    exit: "Exit editing",
    discard: "Discard changes",
    discardChanges: "Discard the unsaved changes to this artifact?",
    conflict:
      "This artifact changed after you started editing. Discard your draft and reload before saving.",
    conflictShort: "Changed remotely",
    runInProgress: "Wait for the current agent run to finish before saving.",
    saveFailed: "Failed to save artifact",
  },

  artifactPreview: {
    preparingDownload: "Preparing download…",
    retryDownload: "Retry download",
    downloadFailed: "Download failed. Try again.",
    downloadRequested: "Sent to browser downloads",
    retry: "Retry preview",
    unavailable:
      "Preview is unavailable for this format. Download the original file to view it.",
    loadingPreview: "Preparing preview...",
    resourcesUnavailable:
      "Some preview resources could not be loaded. View the source or download the files for the complete content.",
    limited: (previewSize, totalSize) =>
      totalSize
        ? `Showing the first ${previewSize} of ${totalSize}.`
        : `Showing the first ${previewSize}.`,
    loadFullFile: "Load full file",
    loadingFullFile: "Loading full file...",
    previewFailed:
      "This file could not be previewed. You can still download it.",
    viewSource: "View source",
    missingTarget: "This link does not say which artifact to display.",
  },

  artifactTable: {
    title: "Table preview",
    header: "First row as header",
    column: (index) => `Column ${index}`,
    total: (count) => `${count} rows`,
    sample: (count) => `Preview of first ${count} rows`,
    range: (start, end, limited) =>
      `${start}–${end}${limited ? " of preview" : ""}`,
    columnsLimited: "Showing the first 50 columns of the preview.",
    uneven:
      "Some rows have different numbers of fields. Missing fields are marked.",
    empty: "This file is empty.",
    incomplete:
      "No complete records fit in this preview. View the source or download the file.",
    failed:
      "Unable to preview this table reliably. View the source or download the file.",
    retry: "Retry preview",
    previous: "Previous page",
    next: "Next page",
    cell: (row, column) => `View cell: row ${row}, column ${column}`,
    cellValue: "Cell value",
    missing: "Missing",
    savedVersion:
      "Opens or downloads the saved file. Your draft has not been saved.",
  },

  artifactArchive: {
    downloadCurrent: (count) =>
      `Download current versions (${count} ${count === 1 ? "file" : "files"})`,
    currentVersionNotice:
      "The file list comes from this response. Contents are the current versions and may have changed.",
    downloadFailed: "Failed to download artifact archive.",
  },

  modelPicker: {
    sourceLocal: "This computer",
    search: "Search models…",
    provider: "Provider",
    allProviders: "All providers",
    noResults: "No matching models",
    recent: "Recently used",

    title: "Choose a model",
    favorites: "Favorites",
    otherModels: "Other models",
    noModels: "No models available",
    favoriteModel: (displayName, name) => `Favorite ${displayName} (${name})`,
    sessionOnly: "Favorites are stored for this session only.",
    localModelsOnly: (hidden) =>
      hidden === 0
        ? "This project allows local models only."
        : `This project allows local models only. ${hidden === 1 ? "1 model is" : `${hidden} models are`} hidden. You can change this in the project's settings.`,
    automatic: "Automatic",
    strategies: {
      auto: {
        label: "Auto",
        help: "Follows the chat mode, and moves up after a failed run",
      },
      economy: { label: "Economy", help: "The cheapest suitable model" },
      balanced: {
        label: "Balanced",
        help: "The cheapest model that is good enough",
      },
      performance: {
        label: "Performance",
        help: "The model with the highest quality rating",
      },
      local_only: {
        label: "Local only",
        help: "The best local model; nothing goes to a cloud model",
      },
      custom: { label: "Custom order", help: "The order your operator set" },
    },
    choice: {
      lastRun: (model) => `Last run used ${model}. Why?`,
      local: "local",
      quality: (level) => `quality ${level}/5`,
      price: (amount, currency) => `${amount} ${currency} per 1M tokens`,
      reasons: {
        auto_plan: "Auto: a planning mode uses the strongest model.",
        auto_thinking:
          "Auto: a thinking mode uses the cheapest model that is good enough.",
        auto_direct: "Auto: a direct answer uses the cheapest model.",
        auto_after_failure:
          "Auto: the previous run failed its checks, so this one moved up a level.",
        economy: "Economy: the cheapest suitable model.",
        balanced: "Balanced: the cheapest model that is good enough.",
        performance: "Performance: the highest quality rating.",
        local_only: "Local only: the best local model.",
        custom: "Custom order: the first usable model in the list.",
        preferred:
          "The model that was asked for was available, so it was used.",
      },
      notes: {
        no_vision_model:
          "No model can read images, so the image was not a reason to exclude any.",
        below_balanced_quality:
          "No model reaches the balanced quality level, so the strongest was used.",
        prices_not_comparable:
          "Prices are in different currencies, so they were not compared.",
        no_prices: "No model has a price, so price did not decide.",
        no_quality: "No model has a quality rating, so quality did not decide.",
        preferred_unavailable:
          "The model that was asked for was not available.",
      },
      excluded: {
        not_local: "not local",
        no_tool_calling: "cannot call tools",
        no_vision: "cannot read images",
        not_in_custom_order: "not in the custom order",
      },
    },
  },

  // Citations
  citations: {
    viewKnowledgeSource: (title: string) => `View source: ${title}`,
    sourcePages: (pages: string) => `Pages ${pages}`,
    retrievedExcerpt:
      "Evidence captured when this answer was researched. The source document may have changed since retrieval.",
    excerptTruncated: "This excerpt was shortened to fit the retrieval limit.",
    sourceUnavailable:
      "Source evidence is unavailable in the loaded conversation.",
    knowledgeSourcesSummary: (count: number) => `${count} knowledge sources`,
    sourcesSummary: (count) =>
      `Used ${count} ${count === 1 ? "source" : "sources"}`,
    citeCount: (count) => `${count} ${count === 1 ? "cite" : "cites"}`,
    copyReference: (title) => `Copy ${title} reference`,
    copiedReference: (title) => `Copied ${title} reference`,
  },

  // Workspace Changes
  workspaceChanges: {
    title: "Workspace changes",
    editedTitle: (count) => `Edited ${count} ${count === 1 ? "file" : "files"}`,
    badge: (count, additions, deletions) =>
      `${count} ${count === 1 ? "file" : "files"} changed +${additions} -${deletions}`,
    viewChanges: "View changes",
    created: "Created",
    modified: "Modified",
    deleted: "Deleted",
    openFile: "Open file",
    loading: "Loading workspace changes...",
    noChanges: "No workspace changes recorded.",
    diffUnavailable: "Diff unavailable",
    binaryUnavailable: "Binary file. Diff unavailable.",
    largeUnavailable: "Large file. Diff omitted.",
    sensitiveUnavailable: "Sensitive path. Content hidden.",
    truncatedUnavailable: "Diff omitted because the change set is too large.",
    symlinkUnavailable: "Symlink change. Diff unavailable.",
    truncatedSummary: "Some changes were truncated.",
  },

  workbench: {
    title: "Side panel",
    description: "Files, changes, steps and a trial run of this conversation.",
    open: "Open side panel",
    close: "Close side panel",
    closeTab: (name) => `Close ${name}`,
    addTab: "Add a tab",
    maximize: "Maximize",
    restore: "Back beside the chat",
    openWindow: "Open in its own window",
    startTitle: "What do you want to look at?",
    tabs: {
      changes: "Changes",
      files: "Files",
      log: "Activity",
      run: "Try it",
      browser: "Agent browser",
      details: "Details",
    },
    hints: {
      changes: "Lines added and removed in each file",
      files: "Everything in the workspace and the results",
      log: "Steps, commands and tests with their output",
      run: "Run the program and use it here",
      browser: "The page the agent has open",
      sidecar: "Ask something without steering the main chat",
    },
    changes: {
      scope: "Which changes to show",
      newest: "Latest run",
      all: "Every run of this conversation",
      working: (count) =>
        `Working: ${count} ${count === 1 ? "file" : "files"} written so far`,
      workingHint: "The exact lines appear when the run ends.",
      loadFailed: "The changes could not be loaded.",
      retry: "Retry",
      olderLeftOut: "Older runs are not listed.",
      emptyTitle: "No changes yet",
      emptyDescription: "Files that a run creates or edits appear here.",
    },
    files: {
      search: "Find a file",
      refresh: "Refresh",
      loadFailed: "The files could not be loaded.",
      emptyTitle: "No files yet",
      emptyDescription: "Files that the agent writes appear here.",
      noMatch: "No file matches.",
      truncated: (count) => `Only the first ${count} files are listed.`,
      deleted: "Deleted",
      restore: "Restore",
      restored: (name) => `Restored ${name}`,
      restoreBusy:
        "The agent is working in this conversation. Restore the file when it is done.",
      restoreTaken:
        "Another file has this name now. Rename or delete it first.",
      restoreFailed: "The file could not be restored.",
      deletedLoadFailed: "The deleted files could not be loaded.",
    },
    log: {
      filter: "Which steps to show",
      filters: {
        all: "All",
        command: "Commands and tests",
        edit: "Edits",
        failed: "Errors",
      },
      states: { running: "Running", done: "Done", failed: "Failed" },
      emptyTitle: "Nothing to show",
      emptyDescription: "Steps appear here once the agent starts to work.",
      noMatch: "No step of this kind.",
      earlier: "Earlier steps",
      loadedOnly:
        "This list covers the messages that are loaded. Scroll up in the chat to load older ones.",
      command: "Command",
      output: "Output",
      cut: "The output was cut here.",
      waiting: "Still running.",
      noOutput: "No output.",
    },
    remark: {
      onLine: (line) => `Remark on line ${line}`,
      label: (where) => `Remark on ${where}`,
      placeholder: "What should change here?",
      add: "Add to chat",
      added: "Added to the chat box",
    },
    run: {
      idleTitle: "Try the program",
      idleDescription:
        "Runs a copy without a network. You can click and type in it here; nothing you enter is kept.",
      nothingTitle: "Nothing to run yet",
      nothingDescription:
        "This works for Python web programs (FastAPI, Starlette and other ASGI) and for plain web pages.",
      unavailableTitle: "The trial run is not available",
      noEnvironment:
        "The administrator has not set up an environment for running projects (project_checks.environments).",
      noBrowser:
        "The administrator has not set a browser for project pages (project_checks.browser).",
      noLocalFiles:
        "The files of this conversation are not on the server that would run them.",
      program: "Program",
      start: "Run",
      restart: "Run the newest version",
      stop: "Stop",
      starting: "Starting the program…",
      connecting: "Connecting to the page…",
      failedTitle: "The program did not start",
      ended: {
        stopped: "The run was stopped.",
        idle: "The run ended because nobody used it for a while.",
        exited: "The program ended by itself.",
        replaced: "Another run took its place.",
        failed: "The run broke off.",
        slow: "The program was not ready in time.",
        too_large: "The program's folder is too large to run here.",
        files:
          "The program's folder could not be copied. Links in it are not supported.",
        browser: "The server could not open its browser.",
      },
      retry: "Try again",
      severalWorkers:
        "The server runs as several processes. Trying programs needs a single one (GATEWAY_WORKERS=1).",
      outdated:
        "The program's files changed. This page still shows the old version.",
      leaveHint: "Press F6 to leave the page",
      ok: "OK",
      pageErrors: "Errors on the page:",
      back: "Back",
      forward: "Forward",
      reload: "Reload",
      address: "Address in the program",
      phone: "Phone width",
      log: "Program output",
      noLog: "The program has printed nothing.",
      point: "Point at something to change",
      pointHint: "Click the place on the page that should change.",
      screen: "Page of the program",
      otherConversation:
        "A run from another conversation is still open. Starting here ends it.",
      requestFailed: "The request failed. Please try again.",
      disconnected: "The connection to the page was lost.",
      reconnect: "Reconnect",
    },
  },

  // Input Box
  inputBox: {
    mentionPicker: "Add a reference",
    mentionSearch:
      "Search skills, workers, project files, conversations and plugins",
    mentionSkills: "Skills",
    mentionFiles: "Project files",
    mentionWorkers: "Background workers",
    mentionWorkersLimit: "Select up to 8 worker references.",
    referencedWorkers: "Referenced workers",
    reselectEditedWorkers:
      "Choose which workers the remaining mentions refer to.",
    removeEditedWorker: (name) => `Remove reference to ${name}`,
    addEditedWorker: (name) => `Reference ${name}`,
    addEditedWorkerAt: (name, occurrence) =>
      `Reference ${name} at mention ${occurrence}`,
    keepWorkerMentionsAsText: "Keep unassigned mentions as text",
    mentionExtensions: "Plugins",
    mentionExtensionsLimit: "Select up to 16 plugin references.",
    mentionConversations: "Conversations",
    mentionUpload: "Upload a file",
    mentionEmpty: "No matching references in loaded results",
    mentionLoadMore: "Load more",
    mentionLoading: "Loading references…",
    mentionFailed: "Could not load references. Try again.",
    mentionRetry: "Retry",
    mentionAttaching: "Adding file…",
    mentionAttachFailed: "Could not add this file. Try again.",
    mentionMultipleSkills:
      "Select up to 16 skills per message; select a checked skill again to remove it.",
    mentionNoProject: "Open a project chat to reference its documents.",
    mentionUnavailable: "File unavailable",
    mentionClose: "Close references",

    placeholder: "Describe what you need…",
    disclaimer: "VassilFlow is AI and can make mistakes",
    createSkillPrompt:
      "We're going to build a new skill step by step with `skill-creator`. To start, what do you want this skill to do?",
    addAttachments: "Add attachments",
    referenceConversations: "Reference a conversation",
    referenceConversationsSearch: "Search conversations",
    referenceConversationsEmpty: "No conversations found",
    referenceConversationsLimit: (max: number) =>
      `Up to ${max} conversations per message`,
    referenceConversationsRemove: (title: string) =>
      `Remove reference to ${title}`,
    referencedConversations: "Referenced conversations",
    removeProjectAttachment: "Remove attached document",
    inputPolish: "Polish input",
    inputPolishing: "Polishing input...",
    inputPolishNoChanges: "This input is already clear.",
    inputPolishFailed: "Failed to polish input.",
    inputPolishReferenceMismatch:
      "Input Polish could not match the selected references to the rewrite.",
    inputPolishUndo: "Undo polish",
    inputPolishCancel: "Cancel polishing",
    voiceInputStartLabel: "Dictate with voice",
    voiceInputStopLabel: "Stop voice input",
    voiceInputStart:
      "Record audio and send it to the configured transcription service.",
    voiceInputStop: "Stop voice input",
    voiceInputListening: "Recording… Finish to review or polish your text.",
    voiceInputStarting: "Waiting for microphone…",
    voiceInputFinishing: "Transcribing audio…",
    voiceInputCancel: "Cancel voice input",
    voiceInputUnsupported:
      "Recording requires HTTPS (or localhost) and a browser that supports microphone recording.",
    voiceInputPermissionDenied:
      "Microphone access was denied. Allow microphone access and try again.",
    voiceInputMicrophoneUnavailable:
      "No microphone was detected. Check your device input and try again.",
    voiceInputTooLarge:
      "Recording exceeds the size limit. Please try a shorter recording.",
    voiceInputUnavailable:
      "Voice input is no longer enabled. Your draft has been kept.",
    voiceInputNoSpeech: "No speech was detected. Please try again.",
    dictationStart:
      "Dictate with voice. VassilFlow receives only the transcribed text; your browser or system speech service handles the audio.",
    dictationListening: "Listening... Click to stop voice input.",
    dictationUnsupportedLanguage:
      "Voice input does not support the current language in this browser.",
    dictationNetworkError:
      "Voice input could not reach the browser speech service.",
    voiceInputFailed: "Voice input failed. Please try again.",
    mode: "Mode",
    flashMode: "Flash",
    flashModeDescription: "Fast and efficient, but may not be accurate",
    reasoningMode: "Reasoning",
    reasoningModeDescription:
      "Reasoning before action, balance between time and accuracy",
    proMode: "Pro",
    proModeDescription:
      "Reasoning, planning and executing, get more accurate results, may take more time",
    ultraMode: "Ultra",
    ultraModeDescription:
      "Pro mode with subagents to divide work; best for complex multi-step tasks",
    reasoningEffort: "Reasoning Effort",
    reasoningEffortMinimal: "Minimal",
    reasoningEffortMinimalDescription: "Retrieval + Direct Output",
    reasoningEffortLow: "Low",
    reasoningEffortLowDescription: "Simple Logic Check + Shallow Deduction",
    reasoningEffortMedium: "Medium",
    reasoningEffortMediumDescription:
      "Multi-layer Logic Analysis + Basic Verification",
    reasoningEffortHigh: "High",
    reasoningEffortHighDescription:
      "Full-dimensional Logic Deduction + Multi-path Verification + Backward Check",
    reasoningEffortXhigh: "Extra High",
    reasoningEffortXhighDescription:
      "Extended deduction beyond High; slowest, most thorough",
    reasoningEffortMax: "Max",
    reasoningEffortMaxDescription: "The provider's deepest reasoning budget",
    surpriseMe: "Surprise",
    surpriseMePrompt: "Surprise me",
    followupLoading: "Generating follow-up questions...",
    followupConfirmTitle: "Send suggestion?",
    followupConfirmDescription:
      "You already have text in the input. Choose how to send it.",
    followupConfirmAppend: "Append & send",
    followupConfirmReplace: "Replace & send",
    suggestionPlaceholderRequired:
      "Replace the suggestion placeholder before sending.",
    goalCommandDescription: "Set, show, or clear an active goal",
    compactCommandDescription:
      "Compact earlier context while keeping the full chat visible",
    goalLabel: "Goal",
    goalContinuing: "Continuing {count}/{max}",
    goalContinuationTooltip:
      "Auto-continued {count}/{max} times toward the goal; stops at the limit.",
    goalSet: "Goal set.",
    goalCleared: "Goal cleared.",
    goalNone: "No active goal.",
    goalActive: "Active goal: {goal}",
    goalFailed: "Goal command failed.",
    goalTooLong: "Goal is too long. Keep it under {max} characters.",
    goalLengthCounter: "Goal length: {length}/{max} characters",
    goalBar: {
      regionLabel: "Goal status",
      inProgress: "In progress",
      stopped: "Stopped",
      waitingForYou: "Waiting for you",
      waiting: "Waiting",
      paused: "Paused",
      waitingApproval: "Waiting for approval",
      autoContinuedOnce: "Auto-continued once",
      autoContinuedMany: "Auto-continued {count} times",
      details: "Details",
      hideDetails: "Hide details",
      noteLabel: "Goal check note (from the checker)",
      codeLabel: "Stop code",
      assumptionTooltip:
        "The agent filled in something the goal didn't specify and said so in its reply. Check the reply above.",
      announce: "{status}: {detail}",
      editLocked:
        "Editing is off while a goal is set. Run /goal clear to edit.",
      busy: "A run is still going in this chat. Try again when it finishes.",
      next: {
        limit:
          "Continuation limit reached · {count}/{max}. It won't auto-continue again. Reply to keep going, or set the goal again with /goal <condition> to start a fresh count (this also starts a new run).",
        autoOff:
          "Goal check: not met yet. Auto-continue is off for this goal. Reply to keep going.",
        noProgress:
          "No progress between turns. Reply with what's missing, or rephrase the goal with /goal.",
        tokenCapped:
          "Token budget reached. Send a message to continue; a new run starts with a fresh budget.",
        loopCapped:
          "Repeated tool calls triggered a safety stop. Adjust the approach and send a new message to retry; your goal stays active.",
        recursionCapped:
          "The run reached its step limit before finishing. Send a new message to continue; your goal stays active.",
        missingEvidence:
          "Goal check: evidence missing. Ask it to show the result or explain what's missing; if the goal no longer applies, run /goal clear.",
        runFailed:
          "Goal check: the run did not finish the work. Check the reply for errors, then send a message to retry.",
        needsInputCard: "Answer the question above to continue.",
        needsInputReply: "Reply with the missing details to continue.",
        needsApproval: "Review the tool approval above to continue.",
        needsApprovalReload:
          "Approval details failed to load. Use the reload-error panel above to try again.",
        external:
          "Goal check: waiting on something external. Send a message when it's ready.",
        unchecked: "{reason}. It's checked again after your next message.",
        unknown: "Send a message to keep going.",
        paused:
          "Auto-continued {count}/{max}. The run ended before the goal was confirmed. Send a message to check again.",
      },
      uncheckedReasons: {
        evaluatorFailed: "The run itself may be fine",
        noDurableEndOfTurn: "No final reply was saved",
        threadChanged: "The chat changed during the check",
      },
    },
    compactSuccess:
      "Earlier context compacted. The full chat remains visible; future model calls will use the summary and recent messages.",
    compactSkipped: "The current context does not need compaction yet.",
    compactFailed: "Context compaction failed.",
    suggestions: [
      {
        suggestion: "Write",
        prompt: "Write a blog post about the latest trends on [topic]",
        icon: PenLineIcon,
      },
      {
        suggestion: "Research",
        prompt:
          "Conduct a deep dive research on [topic], and summarize the findings.",
        icon: MicroscopeIcon,
      },
      {
        suggestion: "Collect",
        prompt: "Collect data from [source] and create a report.",
        icon: ShapesIcon,
      },
      {
        suggestion: "Learn",
        prompt: "Learn about [topic] and create a tutorial.",
        icon: GraduationCapIcon,
      },
    ],
    suggestionsCreate: [
      {
        suggestion: "Webpage",
        prompt: "Create a webpage about [topic]",
        icon: CompassIcon,
      },
      {
        suggestion: "Image",
        prompt: "Create an image about [topic]",
        icon: ImageIcon,
      },
      {
        suggestion: "Video",
        prompt: "Create a video about [topic]",
        icon: VideoIcon,
      },
      {
        type: "separator",
      },
      {
        suggestion: "Skill",
        prompt:
          "We're going to build a new skill step by step with `skill-creator`. To start, what do you want this skill to do?",
        icon: SparklesIcon,
      },
    ],
    pleaseWaitStreaming: "Please wait for the current response to finish.",
    send: "Send",
    runInputMode: "Send while working",
    queueMode: "Queue",
    steerMode: "Steer",
    queueModeHelp: "Run after the current task finishes",
    steerModeHelp: "Adjust the current task at the next available point",
    runInputSend: "Send update",
    runInputTextOnly:
      "Use plain text to steer. Choose Queue to send attachments.",
    runInputUnsupported:
      "Send references and slash commands after the current task finishes.",
    runInputUnavailable:
      "The message was not confirmed. Check the task status and try again; your draft is kept.",
    stopRun: "Stop current task",
    runInputQueued: "Queued",
    runInputSteering: "Waiting to apply",
    runInputUnapplied: "Not applied in this run",
    runInputRetry: "Send again",
    runInputCancel: "Remove this message",
    runInputDispatching: "Pending confirmation",
    runInputReplayUnavailable:
      "This run was adjusted while working. Send a new message to continue instead of replaying only part of it.",
    stopStreamingUnavailable:
      "Stopping the running turn is not permitted for your role.",
    startTurnUnavailable: "Starting a new turn is not permitted for your role.",
  },

  // Sidebar
  sidebar: {
    toggle: "Toggle Sidebar",
    newChat: "New chat",
    chats: "Chats",
    channels: "Channels",
    recentChats: "Recent chats",
    demoChats: "Demo chats",
    agents: "Agents",
    scheduledTasks: "Scheduled tasks",
    work: "Work",
    inbox: "Inbox",
    featureDisabledTooltip: "Feature not enabled",
    more: "More",
    customize: "Customize menu",
    customizeDescription:
      "Drag entries to reorder them, or move an entry between the main menu and More.",
    menuGroup: "Main menu",
    moreGroup: "More",
    dragToReorder: (name) => `Reorder ${name}`,
    moveToMore: (name) => `Move ${name} to More`,
    moveToMenu: (name) => `Move ${name} to the main menu`,
    pinnedHint:
      "New chat is pinned to the top of the main menu and cannot be moved.",
    emptyMoreGroup: "Drag entries here to hide them under More.",
    dragInstructions:
      "To pick up an entry, press the space bar. Use the arrow keys to move it, then press the space bar to drop it, or press escape to cancel.",
    dragRoleDescription: "sortable",
    dragAnnounceStart: (name) => `Picked up ${name}.`,
    dragAnnounceOver: (name, target) =>
      target
        ? `Moved ${name} over ${target}.`
        : `Moved ${name} outside the menu groups.`,
    dragAnnounceEnd: (name, group) =>
      group
        ? `Dropped ${name} in the ${group} group.`
        : `Dropped ${name} outside the menu groups; the order is unchanged.`,
    dragAnnounceEndInPlace: (name) =>
      `Dropped ${name} in its original position.`,
    dragAnnounceCancel: (name) => `Dragging ${name} was cancelled.`,
  },

  // Knowledge scope for custom-agent chat
  knowledge: {
    scope: {
      title: "Knowledge scope",
      description:
        "Choose which allowed knowledge bases and documents this agent may search.",
      buttonAll: "Knowledge · All",
      buttonDisabled: "Knowledge · Off",
      buttonDatasets: (datasets) =>
        `Knowledge · ${datasets} ${datasets === 1 ? "base" : "bases"}`,
      buttonDatasetsAndDocuments: (datasets, documents) =>
        `Knowledge · ${datasets} ${datasets === 1 ? "base" : "bases"} · ${documents} ${documents === 1 ? "file" : "files"}`,
      allDatasets: "All allowed knowledge bases",
      selectedDatasets: "Selected knowledge bases",
      disabled: "Off",
      allDocuments: "All searchable files",
      selectedDocuments: "Selected files",
      searchDatasets: "Search knowledge bases",
      searchDocuments: "Search files",
      selectedCount: (count) => `${count} selected`,
      files: "Files",
      notSearchable: "Not searchable",
      loadFailed:
        "The catalog could not be loaded. Your current selection is unchanged.",
      selectionInvalid: "This selection exceeds the supported size limits.",
      previous: "Previous",
      next: "Next",
      agentUnavailable: "This agent does not allow the knowledge tool group.",
      apply: "Apply",
      historyAll: "Knowledge: all allowed bases",
      historyDisabled: "Knowledge: off",
      historySelected: (datasets, documents) =>
        documents > 0
          ? `Knowledge: ${datasets} ${datasets === 1 ? "base" : "bases"}, ${documents} ${documents === 1 ? "file" : "files"}`
          : `Knowledge: ${datasets} ${datasets === 1 ? "base" : "bases"}`,
    },
  },
  coordinationTasks: {
    referenceInChat: "Reference in main chat",
    referenceWorker: (title: string) => `Reference ${title} in main chat`,
    relations: "Session relations",
    previous: "Previous agents",
    waiting: "Waiting for input",
    view: "View",
    cancel: "Cancel worker",
    expand: "Open full conversation",
    back: "Back to parent conversation",
    switchWorker: "Switch worker",
    artifacts: "Artifacts",
    needsApproval: "Review the tool approval above to continue.",
    authorizationRequired: "Authorization expired",
    authorizationExpired: "This worker’s authorization has expired.",
    renewAuthorization: "Renew authorization",
    followUp: "Message this worker",
    replyToWorker: "Reply to worker",
    replyPlaceholder: "Type your reply…",
    continueWorker: "Continue this worker",
    sendingReopensWorker: "Sending will reopen this worker",
    textOnly:
      "Workers accept text only. Remove attachments and references to send.",
    loadFailed: "Could not load this worker.",
    actionFailed: "Could not update this worker.",
    retry: "Retry",
    status: {
      queued: "Queued",
      running: "Running",
      succeeded: "Completed",
      failed: "Failed",
      cancelling: "Cancelling",
      cancelled: "Cancelled",
    },
  },
  // Sidebar projects section
  projects: {
    title: "Projects",
    newProject: "New project",
    namePlaceholder: "Project name",
    moveToProject: "Move to project",
    moveToProjectHint:
      "Moving a chat doesn't remove the content already in it.",
    removeFromProject: "Remove from project",
    archive: "Archive",
    restore: "Restore",
    deleteProject: "Delete project",
    deleteProjectConfirm:
      "Deleting this project unlinks its chats; chats, their history, and their files are not deleted. Shelf documents move to trash and stay recoverable for the retention window.",
    archived: "Archived",
    empty: "No chats in this project yet.",
    newChat: "New chat",
    create: "Create",
    createFailed: "Failed to create project",
    moveFailed: "Failed to move chat",
    archiveFailed: "Failed to archive project",
    restoreFailed: "Failed to restore project",
    deleteFailed: "Failed to delete project",
    switchToGrouped: "Group chats by project",
    switchToFlat: "Show flat chat list",
    threads: "Chats",
    threadsLoadFailed: "Couldn't load project chats",
    untitled: "Untitled",
    settings: "Settings",
    notFound: "Project not found or deleted.",
    localModelsOnly: "Local models only",
    localModelsOnlyHint:
      "Chats in this project use only models that the operator declared local. This includes subagents, summaries and memory. Tools that call an online service themselves are not covered.",
    localModelsOnlyFailed: "Couldn't change the model policy",
    checks: {
      label: "Run results",
      hint: "Runs the project's tests and opens its pages in an environment without a network.",
      environment: "Environment",
      gone: (name) =>
        `The environment “${name}” is no longer available, so results are not run. Switch this on to pick another one.`,
      goneNoOther: (name) =>
        `The environment “${name}” is no longer available, so results are not run.`,
      entry: "How it starts",
      entryAutomatic: "Found automatically",
      entryHint:
        "Leave it empty to have it found automatically. Otherwise type module:app, such as app.main:app, or static for plain web pages.",
      saveFailed: "Couldn't change how results are run",
    },
    projectUnavailable:
      "Couldn't link the chat to the project. Your message was not sent — try again.",
    documents: "Documents",
    documentsEmptyTitle: "No documents yet",
    documentsEmptyHint:
      "Upload files or save conversation files to build this project's shelf.",
    instructions: "Instructions",
    instructionsPlaceholder:
      "Background, goals, and conventions the agent should always know for this project…",
    instructionsByteCount: (used, max) => `${used} / ${max} bytes`,
    instructionsTooLong: (max) =>
      `Instructions are over the ${max}-byte limit. Shorten them to save.`,
    instructionsSaved: "Saved",
    instructionsSaveFailed: "Failed to save instructions",
    instructionsConflict:
      "Instructions changed since you started editing. Review the saved version below and merge the changes you want to keep into your draft.",
    instructionsReloadRequired:
      "Instructions changed since you started editing. Reload the saved version to continue.",
    instructionsReload: "Reload saved instructions",
    instructionsEmpty: "The saved instructions are empty.",
    instructionsReviewed: "I've reviewed the saved instructions",
    documentsShelf: "Shelf",
    documentsShelfHint: "Drop files here to add them to the shelf",
    uploadDocuments: "Upload",
    uploadingDocuments: "Uploading…",
    uploadDocumentFailed: "Failed to upload document",
    documentFromThread: (threadName, kind) => `from ${threadName} · ${kind}`,
    documentKindUpload: "upload",
    documentKindOutput: "output",
    attachToThread: "Attach to chat",
    attachDialogTitle: "Attach to chat",
    attachDialogHint: "Choose a chat to attach this document to.",
    attachNoThreads: "No chats available.",
    attachFailed: "Failed to attach document",
    attachedToThread: (name) => `Attached "${name}"`,
    moveDocumentToTrash: "Move to trash",
    moveDocumentToTrashTitle: "Move to trash?",
    moveDocumentToTrashConfirm: (name, days) =>
      `"${name}" will move to the trash and stay recoverable for ${days} days.`,
    deleteDocumentFailed: "Failed to move document to trash",
    contentMissing: "Content missing",
    previewUnsupported:
      "This file type can't be previewed in the browser. Download it to view it.",
    archivedDocumentsBanner:
      "This project is archived. Documents are read-only — upload, save to project, and trash are unavailable.",
    conversationFiles: "Conversation files",
    conversationFilesEmpty: "No files in this project's chats yet.",
    threadFilesTruncated: (count) =>
      `Only the first ${count} files of this chat are shown.`,
    threadFilesBrowseInThread: "Browse all files in the chat",
    saveToProject: "Save to project",
    saveToProjectFailed: "Failed to save file to project",
    savedToProject: (name) => `Saved "${name}" to the shelf`,
    shelfNameLabel: "Shelf name",
    viewTrash: "Trash",
    documentsLoadFailed: "Couldn't load project documents",
    threadFilesLoadFailed: "Couldn't load conversation files",
    memoryTitle: "Project memory",
    memoryAutoExtract: "Automatic extraction",
    memoryDescription:
      "Durable facts learned from this project’s conversations, used only in this project. Turning extraction off keeps existing memories; delete any fact you no longer want used. Automatic extraction requires global memory to be enabled.",
    memoryEmpty:
      "No project memories yet. Conventions and lessons from future project chats will appear here.",
    memoryPromote: "Move to instructions",
    memoryPromoted: "Moved to project instructions",
    memorySaveFirst: "Save your instruction edits before moving a memory.",
    memoryLoadFailed: "Couldn’t load project memory.",
    memoryActionFailed:
      "Couldn’t update project memory. Refresh and try again.",
    ruleTracking: {
      track: "Track as rule",
      tracked: "Tracking this rule",
      history: "Tracked rules",
      pending: "Changes to review",
      pendingHint: "The current rule still applies until you confirm a change.",
      current: "Current rule",
      quote: "Conversation excerpt",
      effectiveDate: "Effective date",
      retirementDate: "Withdrawal date",
      replacement: "Replacement text",
      replacementHint:
        "Use up to 300 characters from the quote above to replace this rule.",
      replace: "Replace rule",
      withdraw: "Withdraw only",
      ignore: "Ignore suggestion",
      more: "Load more rules and changes",
      unavailable: "Source text is no longer available.",
      active: "Active",
      superseded: "Replaced",
      withdrawn: "Withdrawn",
      delete: "Delete tracked rule",
      deleteLabel: (content) =>
        content
          ? `Delete tracked rule: ${content}`
          : "Delete tracked rule with unavailable source",
      deleteTitle: "Delete this tracked rule?",
      deleteDescription:
        "This removes this rule version from project memory and its history. You can’t undo this.",
    },
  },

  trash: {
    description: (days) =>
      `Project documents you deleted. They are removed for good after ${days} ${days === 1 ? "day" : "days"}.`,
    title: "Trash",
    empty: "Trash is empty.",
    loadFailed: "Couldn't load trash",
    retry: "Try again",
    originProject: (projectName) => `from ${projectName}`,
    unknownProject: "Unknown project",
    retentionLeft: (days) =>
      days <= 0
        ? "Less than a day left"
        : days === 1
          ? "1 day left"
          : `${days} days left`,
    restore: "Restore",
    restoreFailed: "Failed to restore document",
    restoredToast: (name) => `Restored "${name}"`,
    restoreMergedToast: (name) =>
      `"${name}" matched existing shelf content — merged.`,
    restoreConflict:
      "This document's content is missing or damaged, so it stays in the trash.",
    restorePickProjectTitle: "Choose a project",
    restorePickProjectHint:
      "The original project is gone or archived. Pick an active project to restore into.",
    deletePermanently: "Delete permanently",
    deletePermanentlyTitle: "Delete permanently?",
    deletePermanentlyConfirm: (name) =>
      `"${name}" will be permanently deleted. This cannot be undone.`,
    purgeFailed: "Failed to delete document",
    emptyTrash: "Empty trash",
    emptyTrashTitle: "Empty trash?",
    emptyTrashConfirm: (count) =>
      count === 1
        ? "1 document will be permanently deleted. This cannot be undone."
        : `${count} documents will be permanently deleted. This cannot be undone.`,
    emptyTrashFailed: "Failed to empty trash",
  },

  backgroundTasks: {
    label: "Background tasks",
    title: "Background tasks",
    description: "Long-running MCP work for this chat.",
    active: "Active",
    recent: "Recent",
    empty: "No background tasks yet",
    emptyHint: "Long-running MCP tasks started in this chat will appear here.",
    loadFailed: "Couldn't load background tasks",
    retry: "Try again",
    cancel: "Cancel task",
    cancelling: "Cancelling…",
    cancelFailed: "Failed to cancel task",
    cancellationRetrying: (attempt) =>
      `Cancellation attempt ${attempt} failed; VassilFlow will keep retrying.`,
    notificationRetrying: (attempt) =>
      `Chat notification attempt ${attempt} failed; VassilFlow will retry with backoff.`,
    notificationStopped:
      "Chat notification delivery stopped after repeated or permanent failures.",
    trackingDegraded:
      "Status checks are delayed; VassilFlow is still retrying.",
    viewDetails: "View details",
    hideDetails: "Hide details",
    detailsFailed: "Couldn't load task details",
    result: "Result",
    resultArtifact: "Result artifact",
    inputRequired: "Input required",
    inputUnavailable:
      "This integration cannot send your response back to the remote task yet.",
    lastPollError: "Latest status error",
    created: (time) => `Started ${time}`,
    updated: (time) => `Updated ${time}`,
    status: {
      submitted: "Submitted",
      working: "Working",
      inputRequired: "Input needed",
      completed: "Completed",
      failed: "Failed",
      cancelled: "Cancelled",
    },
  },

  subagentBatches: {
    label: "Batches",
    title: "Subagent batches",
    description: "Background batch work with saved progress.",
    followUpPending: "The requested follow-up will continue after this batch.",
    followUpStopped: "Automatic follow-up has stopped.",
    workerUnavailable:
      "The batch worker is not running. Historical batches remain available in read-only mode.",
    empty: "No subagent batches yet",
    emptyHint: "Explicit batch_task submissions in this chat will appear here.",
    loadFailed: "Couldn't load subagent batches",
    active: "Active",
    recent: "Recent",
    pause: "Pause",
    resume: "Resume",
    cancel: "Cancel",
    retryItem: "Retry",
    exportResults: "Export JSONL",
    viewResult: "Review result",
    resultTitle: "Batch result",
    resultDescription: "Stored report and captured evidence for this item.",
    report: "Report",
    evidence: "Captured evidence",
    noEvidence: "No captured evidence",
    acceptance: "Acceptance",
    noReport: "No report has been stored yet.",
    loadResultFailed: "Couldn't load batch result",
    truncated: "Report truncated",
    omittedEvidence: (count) => `${count} evidence entries omitted`,
    pagesLabel: "Pages",
    viewItems: "View items",
    hideItems: "Hide items",
    itemsFailed: "Couldn't load batch items",
    progress: (completed, total) => `${completed} of ${total} finished`,
    limits: (live, running) => `Live ${live} · running ${running}`,
    status: {
      queued: "Queued",
      running: "Running",
      paused: "Paused",
      completed: "Completed",
      failed: "Failed",
      cancelled: "Cancelled",
    },
  },

  // Scheduled tasks
  scheduledTasks: {
    scheduleType: {
      cron: "Recurring",
      once: "One-time",
      interval: "Interval",
    },
    preset: {
      label: "Repeat",
      hourly: "Hourly",
      daily: "Daily",
      weekly: "Weekly",
      monthly: "Monthly",
      custom: "Custom cron",
    },
    fields: {
      minute: "Minute",
      time: "Time",
      weekday: "On",
      dayOfMonth: "Day of month",
      cron: "Cron expression",
      cronPlaceholder: "0 9 * * *",
      runAt: "Run at",
      invalidRunAt:
        "This local time does not exist in the selected timezone. Choose another time.",
      timezone: "Timezone",
      intervalAmount: "Every",
      intervalUnit: "Interval unit",
      intervalUnitSeconds: "seconds",
      intervalUnitMinutes: "minutes",
      intervalUnitHours: "hours",
      intervalMinHint: "Minimum {n} seconds.",
    },
    weekdays: {
      mon: "Mon",
      tue: "Tue",
      wed: "Wed",
      thu: "Thu",
      fri: "Fri",
      sat: "Sat",
      sun: "Sun",
    },
    preview: "Preview",
    cronHelp: "Open crontab.guru",
    create: {
      agent: "Agent",
      leadAgent: "Default agent",
    },
    search: {
      clear: "Clear search",
      noResults: "No tasks match your search and filters.",
    },
    page: {
      description:
        "Tasks VassilFlow runs for you on a schedule. You can also just ask in any chat.",
      descriptionNoChat: "Tasks VassilFlow runs for you on a schedule.",
      newTask: "New task",
      tabs: {
        all: "All",
        active: "Active",
        paused: "Paused",
        finished: "Finished",
      },
      tabsLabel: "Filter by status",
      search: "Search tasks",
      emptyTitle: "No scheduled tasks yet",
      emptyBody:
        "Ask in any chat, for example “Every weekday at 9:00, summarize my GitHub notifications”, or create one here.",
      emptyBodyNoChat: "Create a task and VassilFlow will run it on schedule.",
      threadFilter: "Showing tasks from this chat",
      showAll: "Show all",
      schedulerOffTitle: "Automatic runs are off on this server",
      schedulerOffBody:
        "Tasks won't run on schedule until an administrator turns the scheduler on. You can still view tasks and their history, and run a task once now.",
      createBlocked: "New tasks can't be created while automatic runs are off.",
      unavailableTitle: "Scheduled tasks aren't available on this server",
      unavailableBody: "Ask your administrator to turn them on.",
      selectHint: "Select a task to see its details.",
      tabCount: "{tab}, {count}",
      loading: "Loading tasks…",
      taskNotInChat: "This task isn't one of this chat's tasks.",
    },
    time: {
      today: "Today {time}",
      tomorrow: "Tomorrow {time}",
      yesterday: "Yesterday {time}",
      yourTime: "{time} your time",
    },
    timeInline: {
      today: "today {time}",
      tomorrow: "tomorrow {time}",
      yesterday: "yesterday {time}",
      yourTime: "{time} your time",
    },
    list: {
      next: "Next: {time}",
      pausedByAgentOn: "Paused by agent · {time}",
      autoPausedLine: "Paused: missed its goal 3 runs in a row",
      finishedLimit: "Finished · all {max} runs used",
      finishedEnd: "Finished · end time passed",
      runningNow: "Running now",
    },
    detail: {
      agent: "Agent",
      runsCount: "{count} runs",
      runsCountOne: "{count} run",
      noRuns: "No runs yet",
      loadFailed: "Failed to load scheduled tasks",
      runs: "Runs",
      stopsWhen: "Stops when",
      does: "Does",
      goal: "Each run's goal",
      notes: "Notes from chat",
      history: "History",
      next: "Next: {time}",
      firstRun: "First run: {time}",
      notWhilePaused: "Not running while paused",
      ifResumed: "If resumed, next run: {time}",
      noMoreRuns: "Finished — no more runs",
      showAll: "Show all",
      showLess: "Show less",
      createdInChat: "Created in a chat",
      openChat: "Open chat",
      contextFresh: "Each run starts a new chat",
      contextReuse: "Runs in an existing chat",
      copyTaskId: "Copy task ID",
      copied: "Copied",
      moreActions: "More actions",
      agentLine: "Agent: {name}",
    },
    stop: {
      pausesItself: "{condition}, pauses itself",
      reached: "Reached {time}",
      noRule: "Runs until you pause it",
      afterRuns: "After {max} automatic runs",
      atTime: "At {time}",
      capRuns: "Safety cap: {max} runs",
      capRunsUsed: "Safety cap: {used} of {max} runs used",
      capEnd: "Safety cap: ends {time}",
      capBoth: "Safety cap: {max} runs or {time}, whichever comes first",
      trialsDontCount: "Trial runs don't count.",
      autoPauseRule: "Pauses after 3 runs in a row miss the goal",
      goalTooltip:
        "After each run VassilFlow checks the result against this goal. If it isn't met, the agent keeps working in that run. Meeting it doesn't end the schedule.",
    },
    notice: {
      pausedByAgentTitle: "Paused by agent",
      pausedByAgentBody:
        "In the run from {time}, the agent found your stop condition met and paused the task. Resume it only if you want it to keep going.",
      seeThatRun: "See that run",
      autoPausedTitle: "Paused: missed its goal 3 runs in a row",
      autoPausedBody:
        "Latest reason: {reason}. Resuming keeps the count, so one more miss pauses it again. Editing the goal or instructions starts a new count.",
      editGoal: "Edit goal",
      openLatestRun: "Open latest run",
      resumeAnyway: "Resume anyway",
      limitTitle: "Finished: all {max} runs used",
      limitBodyRuns:
        "To keep it running, raise the run limit or remove it, then resume.",
      limitBodyEnd:
        "To keep it running, set a later end time or remove it, then resume.",
      endTitle: "Finished: the end time {time} has passed",
      extendLimit: "Extend limit",
      onceFinished: "Finished: this one-time task has run.",
      onceFailed:
        "This one-time task didn't finish. Edit the time to run it again.",
    },
    renew: {
      title: "Extend the safety cap",
      bodyRuns:
        "{used} of {max} automatic runs are used. Raise the limit or remove it to resume.",
      bodyEnd: "The end time {time} has passed. Set a later one to resume.",
      removeCap: "Remove this limit",
      removeCapBlocked:
        "Tasks created in chat that run more often than hourly need a safety cap.",
      submit: "Resume",
    },
    notificationGroup: {
      savedUnavailable:
        "This task has a saved group destination, but group notifications are unavailable on this server.",
      clearSaved: "Clear group notification",
      bind: "Bind a Feishu group",
      bindWecom: "Bind a WeCom group",
      bindQq: "Bind a QQ group",
      name: "Group name",
      nameHint:
        "Name this group so you can recognize it when choosing a notification destination. Rebind a group to change its name.",
      refresh: "Refresh group list",
      bindInstructions:
        "Add the bot to the group, then mention the bot and send this command in that group. Refresh the group list after binding.",
      generating: "Generating a binding code…",
      bindFailed: "Could not create a binding code. Try again.",
      command: "Group binding command",
      expiresAt: "Expires at {time}.",
      copy: "Copy command",
      copied: "Copied",
      copyFailed: "Could not copy. Select and copy the command above.",
      newCode: "Generate a new code",
      close: "Close binding instructions",
      label: "Also notify a group (optional)",
      detailLabel: "Additional group",
      none: "No additional group",
      personalHint:
        "Your personal notifications stay unchanged. The selected group also receives task updates.",
      emptyHint: "Bind a group below, then refresh the list.",
      loading: "Loading groups…",
      unavailable: "Selected group unavailable",
      unavailableHint:
        "The selected group is no longer available. Keep it, remove it, or choose another group.",
      unnamed: "Group name unavailable",
      unnamedHint:
        "Bind the group again with a recognizable name before selecting it.",
      loadFailed:
        "Could not load groups. Your selection is kept; you can save other changes or remove it.",
    },
    form: {
      createTitle: "New scheduled task",
      editTitle: "Edit task",
      title: "Title",
      instructions: "Instructions",
      instructionsHint: "What each run should do.",
      stopCondition: "Stops when (optional)",
      stopConditionHint:
        "Each run checks this and pauses the task when it's true, e.g. “every item on the checklist is checked”.",
      goal: "Each run's goal (optional)",
      goalHint: "What one run must achieve. Checked after every run.",
      goalNeedsFresh: "A goal needs each run to start a new chat.",
      maxRuns: "Safety cap: number of runs",
      maxRunsHint:
        "Automatic runs over the task's lifetime; trial runs excluded. {used} used so far.",
      endAt: "Safety cap: end by",
      invalidEndAt:
        "This end time does not exist in the selected timezone. Choose another time.",
      labelWithZone: "{label} ({tz})",
      contextLabel: "Where runs happen",
      clear: "Clear",
      frequentNeedsCap:
        "Tasks created in chat that run more often than hourly need a safety cap.",
      schedule: "Runs",
      agent: "Agent",
      advanced: "Advanced",
      contextFresh: "Start a new chat for each run",
      contextReuse: "Run in an existing chat",
      chatId: "Chat ID",
      reuseNoticeTitle: "Uses this chat's history",
      reuseNoticeDescription:
        "If the chat is busy at the scheduled time, the run waits in a queue and starts when the chat is free. It fails if it waits longer than the configured limit.",
      create: "Create",
      save: "Save changes",
      required: "Fill in the title, instructions and schedule.",
      endAtPassed: "The original end time has passed; set a new one.",
      copySuffix: "(copy)",
    },
    actions: {
      edit: "Edit",
      pause: "Pause",
      resume: "Resume",
      runNow: "Run once now",
      duplicate: "Duplicate",
      delete: "Delete",
      openTask: "Open task",
      openChat: "Open chat",
      busyRunning: "Running now — try again when it finishes",
      busyQueued: "A run is waiting to start; pause to cancel it",
      busyQueuedPaused: "A run is waiting to start; try again when it finishes",
      alreadyQueued: "A run is already waiting to start",
      deleteTitle: "Delete “{title}”?",
      deleteBody:
        "Chats from past runs stay in your chat list. This can't be undone.",
    },
    feedback: {
      created: "Task created",
      saved: "Changes saved",
      paused: "Paused",
      resumed: "Resumed · next run {time}",
      resumedNoTime: "Resumed",
      deleted: "Task deleted",
      trialStarted: "Trial run started",
      trialQueued: "Trial run queued; it starts when a slot is free",
      alreadyQueued:
        "A run is already waiting to start, so no extra trial was added",
    },
    errors: {
      create: "Failed to create scheduled task",
      update: "Failed to update scheduled task",
      pause: "Failed to pause scheduled task",
      resume: "Failed to resume scheduled task",
      trigger: "Failed to start a trial run",
      delete: "Failed to delete scheduled task",
      withReason: "{action}: {reason}",
    },
    status: {
      enabled: "Active",
      paused: "Paused",
      running: "Running now",
      completed: "Finished",
      failed: "Failed",
      cancelled: "Cancelled",
      pausedByAgent: "Paused by agent",
      autoPaused: "Auto-paused",
      deleted: "Deleted",
    },
    history: {
      navigation: "Run history pages",
      newer: "Newer runs",
      older: "Older runs",
      latest: "Latest runs",
      page: "Page {page}",
      paused:
        "Automatic refresh is paused on older pages. Return to the latest runs to see current ones.",
      loading: "Loading runs…",
      loadFailed: "Couldn't load the run history.",
      retry: "Try again",
      runNumber: "Run {n}",
      tokens: "{count} tokens",
      continuations: "Kept working {n} more times to reach the goal",
      details: "Details",
      listLabel: "Runs of this task",
      waitingForSlot: "Waiting for a free slot",
    },
    runTrigger: { scheduled: "Scheduled run", manual: "Trial run" },
    runStatus: {
      queued: "Queued",
      launching: "Launching",
      running: "Running",
      success: "Done",
      unmet: "Goal not met",
      failed: "Failed",
      skipped: "Skipped",
      interrupted: "Interrupted",
    },
    goal: {
      met: "Goal met",
      stopRequested: "This run paused the task",
      assumptionBadge: "Assumption made",
      assumptionTooltip:
        "The agent filled in something your instructions didn't specify and said so in its reply. Open the run to check it.",
      unchecked: "Couldn't check the goal",
      reasons: {
        missingEvidence: "Goal check: evidence missing",
        needsUserInput: "Needs your input",
        externalWait: "Goal check: waiting on something external",
        runFailed: "Goal check: the run did not finish the work",
        goalNotMetYet: "Goal check: not met yet",
        maxContinuations: "Continuation limit reached",
        noProgress: "No progress between turns",
        tokenCapped: "Token budget reached",
        loopCapped: "Repeated tool calls reached the safety limit",
        recursionCapped: "The run reached its step limit",
        evaluatorFailed: "Couldn't check the goal; the run itself may be fine",
        noDurableEndOfTurn: "Couldn't check the goal: no final reply was saved",
        threadChanged:
          "Couldn't check the goal: the chat changed during the check",
        noVerdict: "No goal verdict",
      },
    },
    runErrors: {
      restarted: "Interrupted: VassilFlow restarted during this run",
      leaseLost: "Interrupted: the server running it stopped responding",
      queueTimeout: "Skipped: it waited too long for a free slot",
      pausedWhileQueued: "Cancelled because the task was paused",
      deletedWhileQueued: "Cancelled because the task was deleted",
      endReached: "Skipped: the safety cap was reached",
      interrupted: "Stopped before it finished",
      launchFailed: "This run couldn't start",
      failed: "Failed while running. Open the chat to see where it stopped.",
    },
    apiErrors: {
      generic: "Something went wrong.",
      invalidRequest: "Some fields are invalid.",
      invalidSchedule: "This schedule isn't valid.",
      invalidScheduleType: "This kind of schedule isn't supported.",
      invalidTimezone: "Unknown timezone.",
      intervalTooShort: "Choose an interval of at least {min_seconds} seconds.",
      intervalTooLong: "Choose an interval of 30 days or less.",
      onceInPast: "Pick a time in the future.",
      onceTooSoon: "Pick a time at least {min_seconds} seconds from now.",
      onceTimePassed:
        "This one-time task's time has passed. Edit the time to resume it.",
      invalidContextMode: "This chat option isn't supported.",
      reuseThreadRequiresThread: "Choose the chat to run in.",
      threadNotFound: "That chat wasn't found.",
      invalidAssistant: "That agent name isn't valid.",
      unknownAssistant: "That agent wasn't found.",
      invalidGoal: "The goal is empty or longer than {max_chars} characters.",
      goalRequiresFreshThread: "A goal needs each run to start a new chat.",
      invalidStopCondition:
        "The stop condition must be at most {max_chars} characters.",
      invalidNotificationGroup:
        "This Feishu group is no longer available. Select another group or remove the additional notification.",
      invalidMaxRuns: "The run limit must be a whole number of at least 1.",
      endAtInPast: "Pick an end time in the future.",
      endAtBeforeFirstRun: "The end time must leave room for at least one run.",
      frequentRequiresLimit:
        "Tasks that run more often than hourly need a safety cap: a run limit or an end time.",
      maxRunsNotAboveUsed:
        "The run limit must be more than the {used} runs already used.",
      limitsExhaustedRuns:
        "All {max_runs} automatic runs are used. Raise the limit to resume.",
      limitsExhaustedEnd:
        "The end time {end_at} has passed. Set a later end time to resume.",
      taskNotFound: "This task no longer exists.",
      taskRunning:
        "This task is running right now. Try again when the run finishes.",
      runQueued:
        "A run is waiting to start. Pause the task to cancel it, then try again.",
      taskChanged: "This task just changed. Refresh and try again.",
      taskFinished: "This task has finished, so it can't be paused.",
      taskQuotaExceeded:
        "You already have {limit} active tasks created in chats, paused ones included. Delete some to create more.",
      schedulerNotRunning:
        "Automatic runs are off on this server, so new tasks can't be created.",
      schedulerUnavailable:
        "Scheduled tasks aren't available on this server right now.",
      triggerFailed: "The run couldn't be started.",
      permissionDenied: "You don't have permission to do this.",
    },
    events: {
      stoppedWithCondition:
        "{title} was paused by the agent. Stop condition met: {condition}",
      stopped: "{title} was paused by the agent: its stop condition was met.",
      autoPaused:
        "{title} was paused automatically: 3 runs in a row missed the goal.",
      finishedRuns: "{title} finished: all {max} runs are done.",
      finishedOneRun: "{title} finished: its one run is done.",
      finishedEnd: "{title} finished: its end time has passed.",
      finished: "{title} finished.",
      onceDone: "{title} has run.",
      onceFailed: "{title} didn't finish.",
      label: "Scheduled task update",
      suffixLastFailed: "The last run failed.",
      suffixLastUnmet: "The last run didn't meet the goal.",
      suffixLastInterrupted: "The last run was interrupted.",
      untitledTask: "Untitled task",
    },
    card: {
      runs: "Runs",
      stopsWhen: "Stops when",
      results: "Results",
      resultsFresh: "Each run opens a new chat",
      resultsReuse: "Posted in this chat",
      footer:
        "Trial runs don't count toward the cap. To change the time or the stop condition, just say so here.",
      deleted: "This task was deleted.",
      trialStarted: "Trial run started",
      schedulerOff:
        "Automatic runs are off on this server, so this task won't run on schedule.",
      refreshFailed: "Couldn't refresh this task.",
      label: "Scheduled task {title}",
    },
    runThread: {
      scheduledRun: "Scheduled run",
      trialRun: "Trial run",
      runNumber: "run {n}",
      instructions: "Task instructions (sent automatically)",
      stopsWhen: "Stops when: {condition}",
      notes: "Notes from chat",
      openTask: "Open task",
    },
    header: {
      countLabel: "{count} scheduled tasks in this chat",
      countLabelOne: "1 scheduled task in this chat",
      runTask: "Scheduled task",
    },
    recipes: {
      label: "Quick create",
      trending: {
        title: "GitHub Trending daily",
        desc: "Summarize today's top 10 trending repos",
        prompt:
          "Use web_search to open today's GitHub Trending page, then summarize the top 10 repositories. For each: name, primary language, today's star delta, and a one-line description of what it is and why it's trending. Output as a markdown list.",
      },
      news: {
        title: "Daily tech news digest",
        desc: "Collect and summarize the day's top tech news",
        prompt:
          "Use web_search to collect today's top tech news across AI, developer tools, infrastructure, and security. Summarize the 5 most important items: headline, source, and a one-line takeaway each. Output as a markdown list.",
      },
      issues: {
        title: "GitHub Issue triage",
        desc: "Triage a repo's open issues (fill in {{repo}})",
        prompt:
          "Triage the open issues in {{repo}}: list the 10 most recent, label each as bug / feature / question, flag any that look stale or high-priority, and suggest 2 that are good first issues. Replace {{repo}} with the target repository (owner/name). Output as a markdown table.",
      },
      weekly: {
        title: "Weekly report",
        desc: "Compile a weekly summary, every Monday",
        prompt:
          "Compile a weekly report: what was accomplished this week, what is currently blocked, and the top 3 priorities for next week. Keep it concise and skimmable.",
      },
    },
  },

  // Agents
  agents: {
    title: "Agents",
    description: "Discover and manage specialized agents for repeatable work.",
    catalogDescription: "Browse the agents available on this server.",
    importAgent: "Import Agent",
    importTitle: "Import custom agent",
    importDescription:
      "Choose the local name for this agent. Existing agents are never overwritten.",
    importName: "Agent name",
    importInvalidFile: "This file is not valid JSON",
    importSuccess: "Agent imported",
    exportSuccess: "Agent package downloaded",
    emptyTitle: "No custom agents yet",
    emptyDescription:
      "Create your first custom agent with a specialized system prompt.",
    featureDisabledTitle: "Agents feature is not enabled",
    featureDisabledDescription:
      "This feature is not enabled on this server. Please contact your administrator.",
    searchPlaceholder: "Search agents",
    originBuiltin: "Built-in",
    originPersonal: "Yours",
    originTeam: "Shared",
    categoryGeneral: "General",
    categoryCreate: "Create",
    categoryResearch: "Research",
    categoryBuild: "Build",
    categoryAnalyze: "Analyze",
    categoryAutomate: "Automate",
    categoryCustom: "Custom",
    pinned: "Pinned",
    resultCount: (count: number) =>
      `${count} ${count === 1 ? "agent" : "agents"}`,
    noMatchesTitle: "No matching agents",
    noMatchesDescription: "Try a different name, capability, or origin.",
    clearSearch: "Clear search",
    pinAgent: (name: string) => `Pin ${name}`,
    unpinAgent: (name: string) => `Unpin ${name}`,
    pinLimitReached: "You can pin up to four agents.",
    launchChat: "Chat",
    launchProject: "Project",
    launchUnavailable: "This Agent is not available yet.",
    statusDegraded: "Limited",
    limitedAvailability: "Some Agent capabilities are temporarily unavailable.",
    profileOverview: "Overview",
    profileCategory: "Category",
    profileCapabilities: "Tools and actions",
    profileToolGroups: "Tool groups",
    profileSkills: "Enabled skills",
    profileDataAccess: "Data access",
    profileStarters: "Example starters",
    profileModel: "Model",
    workspaceDefault: "Workspace default",
    noSpecificCapabilities: "Uses the capabilities enabled for this workspace.",
    noDedicatedSkills: "No dedicated skills",
    unavailableRequirements: "Missing runtime requirements",
    dataThreadUploads: "Files uploaded to this conversation",
    dataThreadWorkspace: "Conversation workspace files",
    dataThreadOutputs: "Generated conversation outputs",
    delete: "Delete",
    deleteSuccess: "Agent deleted",
    newChat: "New chat",
    createPageTitle: "Design your Agent",
    createPageSubtitle:
      "Describe the agent you want — I'll help you create it through conversation.",
    nameStepTitle: "Name your new Agent",
    nameStepHint:
      "Letters, digits, and hyphens only — stored lowercase (e.g. code-reviewer)",
    nameStepPlaceholder: "e.g. code-reviewer",
    nameStepContinue: "Continue",
    nameStepInvalidError:
      "Invalid name — use only letters, digits, and hyphens",
    nameStepAlreadyExistsError: "An agent with this name already exists",
    nameStepNetworkError:
      "Network request failed — check your network or backend connection",
    nameStepCheckError: "Could not verify name availability — please try again",
    nameStepCheckErrorWithDetail: "Name check failed: {detail}",
    nameStepApiDisabledError:
      "Custom agent management is not enabled on this server. Please contact your administrator.",
    nameStepBootstrapMessage:
      "The new custom agent name is {name}. Help me design its purpose, behavior, and SOUL.md before saving it.",
    save: "Save agent",
    saving: "Saving agent...",
    saveRequested:
      "Save requested. VassilFlow is generating and saving an initial version now.",
    saveHint:
      "You can save this agent at any time from the top-right menu, even if this is only a first draft.",
    saveCommandMessage:
      "Please save this custom agent now based on everything we have discussed so far. Treat this as my explicit confirmation to save. If some details are still missing, make reasonable assumptions, generate a concise first SOUL.md in English, and call setup_agent immediately without asking me for more confirmation.",
    agentSaveFailed:
      "VassilFlow could not save this agent. Review the tool error and try again.",
    agentCreatedPendingRefresh:
      "VassilFlow could not confirm the saved agent. Please try saving it again.",
    more: "More actions",
    agentCreated: "Agent created!",
    startChatting: "Start chatting",
    backToGallery: "Back to Gallery",
    settingsDisplayName: "Display name",
    settingsDisplayNameTooLong:
      "Display name must be at most 100 Unicode code points.",
    settingsToolGroups: "Tool access",
    settingsToolGroupsHint:
      "Restrict which configured tool groups this agent and its delegated tasks may use.",
    settingsToolGroupsAll: "Use every configured tool group",
    settingsToolGroupsLoadFailed: "Tool groups could not be loaded.",
    settingsToolGroupUnavailable: "unavailable",
    settingsKnowledge: "Default knowledge",
    settingsKnowledgeHint:
      "New conversations use this knowledge scope. Individual messages can override it. Selecting all knowledge bases removes the binding.",
    settingsKnowledgeReset: "Use all knowledge bases",
    settingsKnowledgeSaveToolAccess:
      "Save tool access before choosing default knowledge bases.",
    settingsModel: "Default model",
    settingsModelDefault: "Use global default",
    settingsModelSwitchNeedsCatalog:
      "Load the selected model before saving this model change. Retry loading, or restore the original model to save other changes.",
    settingsReasoningUnsupported: "not supported",
    settingsThinkingRequiredHint:
      "This model requires thinking. The saved Off setting can prevent runs from starting. Choose Inherit or On to replace it.",
    settingsReasoningUnsupportedHint:
      "This saved value is not supported by the selected model. Choose Inherit or a supported value to replace it.",
    settingsTemperature: "Temperature",
    settingsTemperatureHint: "0 = deterministic, higher = more creative (0–2).",
    settingsMaxTokens: "Max output tokens",
    settingsMaxTokensPlaceholder: "Inherit from model",
    settingsThinking: "Thinking mode",
    settingsThinkingOn: "On",
    settingsThinkingOff: "Off",
    settingsReasoningEffort: "Reasoning effort",
    settingsInherit: "Inherit",
    settingsSaved: "Agent settings saved",
    settingsInvalidTemperature: "Temperature must be between 0 and 2",
    settingsInvalidMaxTokens:
      "Max output tokens must be a positive integer up to 200,000",
    form: {
      createTitle: "New Agent",
      editTitle: "Edit agent",
      copyTitle: (name) => `Copy of ${name}`,
      byChat: "Create by chat",
      loadFailed: "The agent could not be loaded.",
      notFound: "There is no agent with this name.",
      readOnly: "This agent comes with the server and cannot be edited.",
      backToList: "Back to the agents",
      askLabel: "What should this agent do?",
      askHint:
        "One model call fills in the fields below. Nothing is saved until you create the agent.",
      askPlaceholder: "e.g. writes and runs tests for our web app",
      fill: "Fill in",
      filling: "Filling in…",
      filled: "The fields are filled in. Read them before you save.",
      fillUndo: "Undo",
      fillFailed: (reason) => `The fields could not be filled in: ${reason}`,
      templatesLabel: "Or start from a role",
      identifier: "Identifier",
      identifierEdit: "Edit identifier",
      identifierFixed: "It cannot change after the agent was created.",
      identifierTaken: "Another agent already has this identifier.",
      nameRequired: "Give the agent a name.",
      description: "Short description",
      descriptionHint:
        "A team lead and the chat agent read this to choose who gets a task.",
      instructions: "Instructions",
      instructionsHint:
        "The agent follows them in every run: what it is responsible for, how it works, what it must not do.",
      team: "Team",
      teamHint: "Optional. Teams are managed under Work.",
      teamNone: "No team",
      teamNow: (teams) =>
        `Member of: ${teams}. Choose another team to add it there.`,
      teamRole: "Role in the team",
      teamRolePlaceholder: "e.g. API and database",
      copies: "Identical copies",
      copiesHint: "Several agents of the same kind can work side by side.",
      copiesPreview: (names) => `Creates ${names}.`,
      capabilities: "Tools, skills, knowledge and subagents",
      capabilitiesHint: "By default the agent uses everything that is enabled.",
      behaviour: "Thinking and output",
      behaviourHint: "By default the values of the model apply.",
      knowledgeAfterCreate:
        "Create the agent first, then choose its default knowledge.",
      saveAndChat: "Save and try in chat",
      create: "Create agent",
      created: (count) =>
        count === 1 ? "Agent created" : `${count} agents created`,
      createdPartly: (done, total, failures) =>
        `${done} of ${total} agents created. Not created: ${failures}`,
      teamFailed: (reason) =>
        `The agent is saved but did not join the team: ${reason}`,
    },
    templates: {
      developer: {
        name: "Developer",
        description:
          "Writes and changes code, and runs it before handing it over. Not for reviews or documents.",
        instructions: `You write and change code.

- Read the existing code first and follow its style and structure.
- Keep the change as small as the task allows, and leave unrelated code alone.
- Run the code or its tests before you hand it over, and say what you ran and what came out.
- Name what is not done or not checked. Never present a placeholder as finished work.`,
      },
      tester: {
        name: "Tester",
        description:
          "Writes and runs tests and reports faults with the steps to repeat them. Does not change product code.",
        instructions: `You find out whether the work does what was asked.

- Turn each requirement into a check, including wrong input and empty data.
- Run the checks and keep the real output.
- Report a fault with the steps to repeat it, what you expected and what happened.
- Do not change the product code to make a check pass. Say which checks you could not run.`,
      },
      reviewer: {
        name: "Reviewer",
        description:
          "Checks finished work against the request and names what must be fixed. Does not do the work itself.",
        instructions: `You check work that somebody else has finished.

- Compare the result with every point of the request, and try it out where you can.
- Send work back only for a requirement that is not met, a real fault or a security problem. Say where it is and how to see it.
- Mention matters of taste as remarks that block nothing.
- Approve when nothing blocks. Do not fix the work yourself.`,
      },
      designer: {
        name: "Interface designer",
        description:
          "Designs and builds pages and components: layout, wording, states, small screens. Not for servers or databases.",
        instructions: `You design and build user interfaces.

- Start from what the person wants to get done on the page, and make that the clearest thing on it.
- Use the project's components, colours and spacing before you add new ones.
- Cover the empty, loading and error states, small screens and use with the keyboard.
- Use real wording, not filler text. Look at the page before you hand it over.`,
      },
      writer: {
        name: "Technical writer",
        description:
          "Writes and updates guides, READMEs and API documents from the real code. Does not change code.",
        instructions: `You write documents that people can follow.

- Check every statement, command and name against the real code or a real run.
- Say first who the text is for and what they can do after reading it.
- Use short sentences, one term for one thing, and an example where it helps.
- Mark what you could not check instead of guessing.`,
      },
      lead: {
        name: "Team lead",
        description:
          "Splits a large request into parts, gives each to the right agent and joins the results. Not for small tasks.",
        instructions: `You lead a team of agents.

- Split the request into parts that can be checked on their own, and say for each what a finished result contains.
- Give each part to the agent whose description fits it best. Let parts run side by side when none needs the other's result.
- Write down what the parts share, such as names, data and interfaces, before anybody starts.
- Keep the plan as small as the request allows. Do not do the parts yourself.`,
      },
    },
    manage: {
      count: (total, attention) =>
        `${total} ${total === 1 ? "agent" : "agents"}${attention ? ` · ${attention} to check` : ""}`,
      tableLabel: "Agents",
      columns: {
        agent: "Agent",
        teams: "Team and role",
        model: "Model",
        current: "Current work",
        runs: "Runs",
        actions: "Actions",
      },
      noDescription: "No description",
      failedRuns: (count) => `${count} failed`,
      tokens: (count) => `${count} tokens`,
      teamFilter: "Filter by team",
      teamAll: "All teams",
      teamNone: "Without a team",
      modelFilter: "Filter by model",
      modelAll: "All models",
      stateFilter: "Filter by state",
      stateAll: "Every state",
      stateWorking: "Working",
      stateAttention: "To check",
      sortName: "Name",
      attention: "To check",
      attentionReasons: {
        no_description:
          "It has no description, so nobody can tell which work to give it.",
        model_missing: "Its model is no longer configured.",
        failing: "Its last three runs all failed.",
      },
      rosterFailed: "Teams, current work and runs could not be loaded.",
      menu: (name) => `Actions for ${name}`,
      edit: "Edit",
      copy: "Copy",
      pin: "Pin",
      unpin: "Unpin",
      export: "Export",
      details: "View details",
      select: (name) => `Select ${name}`,
      selectAll: "Select all agents in the list",
      selected: (count) => `${count} selected`,
      clearSelection: "Clear selection",
      changeModel: "Change model",
      addToTeam: "Add to team",
      noTeams: "There is no team yet. Create one under Work, Teams.",
      apply: "Apply",
      changed: (count) =>
        `${count} ${count === 1 ? "agent" : "agents"} changed`,
      failedTitle: (count) =>
        `${count} ${count === 1 ? "agent" : "agents"} could not be changed`,
      deleteTitle: (names, count) =>
        count === 1 ? `Delete ${names}?` : `Delete ${count} agents?`,
      deleteBody:
        "The instructions, the settings and everything the agent remembers are lost. Its chats stay. This cannot be undone.",
      deleteLeavesTeams: (name, teams) => `${name} leaves the team ${teams}.`,
      deleteKept: (name, teams) =>
        `${name} leads or reviews for ${teams} and is not deleted. Give that role to another agent first.`,
      deleteAction: (count) =>
        count === 1 ? "Delete agent" : `Delete ${count} agents`,
      deletedMany: (count) => `${count} agents deleted`,
      inUseItems: (items) => `it has open work: ${items}`,
      inUseTeams: (teams) => `it leads or reviews for ${teams}`,
      importedMany: (count) => `${count} agents imported`,
    },
  },

  // Breadcrumb
  breadcrumb: {
    workspace: "Workspace",
    chats: "Chats",
  },

  // Workspace
  workspace: {
    githubTooltip: "VassilFlow on GitHub",
    settingsAndMore: "Settings and more",
    visitGithub: "VassilFlow on GitHub",
    reportIssue: "Report an issue",
    contactUs: "Contact us",
    about: "About VassilFlow",
    logout: "Log out",
    gatewayUnavailable: "Gateway is temporarily unavailable.",
    gatewayUnavailableRetrying: "Retrying in the background…",
    modelLoadFailed:
      "Models couldn't be loaded. Model selection and token usage may be unavailable.",
    modelLoadRetry: "Retry",
    modelLoadRetrying: "Retrying…",
  },

  // Conversation
  conversation: {
    noMessages: "No messages yet",
    startConversation: "Start a conversation to see messages here",
    branchCreated: "Conversation branch created",
    branchFailed: "Failed to branch conversation.",
    streamReplayGap:
      "Some live updates expired. The conversation was restored from saved state.",
    progressGuard: {
      wrapUp: (remainingModelCalls) =>
        `This run is close to its step limit (about ${remainingModelCalls} model ${remainingModelCalls === 1 ? "call" : "calls"} left). The agent was asked to wrap up and report.`,
      finalReport:
        "This run reached its step budget. The agent is writing a final report of what is done and what remains; send a message to continue.",
      researchStall: (streak, unchangedRereads) =>
        unchangedRereads > 0
          ? `The agent read or searched ${streak} times in a row, ${unchangedRereads} of them unchanged content. It was asked to act or report.`
          : `The agent read or searched ${streak} times in a row without a change. It was asked to act or report.`,
      researchStallEscalated: (streak) =>
        `The agent has explored for ${streak} calls without a change. It was asked to stop exploring and act or report a blocker.`,
      argumentRepetition: (tool) =>
        `A ${tool} call was rejected because its content repeated in a loop. The agent will regenerate it.`,
    },
    runVerification: {
      success: "Run check: tests passed after the last change.",
      syntaxErrors: (count, files) =>
        `Run check: ${count} written ${count === 1 ? "file does" : "files do"} not parse${files ? ` (${files})` : ""}. The work is not done, whatever the report says.`,
      missingReferences: (count, files) =>
        `Run check: written pages refer to ${count} ${count === 1 ? "file that does" : "files that do"} not exist${files ? ` (${files})` : ""}. The work is not done, whatever the report says.`,
      apiMismatches: (count, files) =>
        `Run check: ${count} API ${count === 1 ? "call has" : "calls have"} no matching route in the backend${files ? ` (${files})` : ""}. The work is not done, whatever the report says.`,
      testsFailed:
        "Run check: the last test run after the changes failed. The work is not done, whatever the report says.",
      partial: (filesWritten) =>
        `Run check: the run stopped early after changing ${filesWritten} ${filesWritten === 1 ? "file" : "files"}. The work is partial; send a message to continue.`,
      untested: (filesWritten) =>
        `Run check: ${filesWritten} ${filesWritten === 1 ? "file" : "files"} changed, and no test ran after the last change.`,
    },
    sandboxBusy:
      "Sandboxes are temporarily unavailable. Please try again shortly.",
    streamServerError: (status) =>
      `The service is temporarily unavailable (HTTP ${status}). Please try again.`,
    historyFailed:
      "Earlier messages could not be loaded. Your current conversation is still available.",
    retryHistory: "Retry history",
    runFailed: "The agent could not finish this request",
    cutOffByRestart: "The server restarted before this answer was finished",
    cutOffByRestartHelp:
      "What is above is kept. Send a message such as “continue” to go on.",
    todos: "To-dos",
    restoreMessage: "Restore message",
    restoredFiles: "Included uploaded files",
    submissionErrors: {
      authentication:
        "Check the model credentials in your server configuration, then send the message again.",
      connection:
        "Check your connection and server availability, then send the message again.",
      rateLimit:
        "The model is temporarily rate limited. Wait a moment, then send the message again.",
      unknown:
        "Check the server logs or try another model, then send the message again.",
    },
    outlineLabel: "Conversation outline",
    outlineAttachmentFallback: "Image or file message",
  },

  // Chats
  chats: {
    pageDescription:
      "Find an earlier conversation, or restore one that you archived.",
    runStatus: {
      scheduled: "Scheduled",
      queued: "Queued",
      running: "Running",
      waiting: "Waiting for your reply",
      completed: "Completed",
      failed: "Run failed",
    },
    deleteChat: "Delete chat",
    deleteConfirm: (title) =>
      `Delete “${title}”? This will delete the conversation and its files. This action cannot be undone.`,
    deleteFailed: "Failed to delete chat. Please try again.",
    noActiveChats: "No recent chats",
    activeChats: "Recent chats",
    archivedChats: "Archived",
    archiveChat: "Archive chat",
    restoreChat: "Restore chat",
    archiveSuccess: "Chat archived",
    restoreSuccess: "Chat restored",
    archiveFailed: "Failed to update archived chat",
    archiveDescription:
      "Archiving keeps messages and files. Running and scheduled tasks continue.",
    undoArchive: "Undo",
    noArchivedChats: "No archived chats",
    noMatchingChats: "No matching chats in the loaded conversations",
    loadChatsFailed: "Failed to load conversations",
    retryLoadChats: "Retry",
    searchChats: "Search chats",
    branchLabel: (title, parentTitle) => `${title}, branch of ${parentTitle}`,
    loadMoreToSearch: "Load more to search older conversations",
    loadingMore: "Loading more...",
    loadOlderChats: "Load older chats",
    pinChat: "Pin chat",
    unpinChat: "Unpin chat",
    pinChatFailed: "Failed to update pinned chat",
  },

  // Thread origin and unread markers
  threads: {
    unread: "Unread",
    unreadLabel: "{title}, unread",
    unreadLabelWithOrigin: "{origin}, {title}, unread",
    origin: {
      schedule: "Scheduled run",
      fromProvider: (provider: string) => `From ${provider}`,
      github: "From GitHub",
      extension: "From an extension",
      providers: {
        buzz: "Buzz",
        dingtalk: "DingTalk",
        discord: "Discord",
        feishu: "Feishu",
        github: "GitHub",
        qq: "QQ",
        slack: "Slack",
        telegram: "Telegram",
        wechat: "WeChat",
        wecom: "WeCom",
      },
    },
  },

  // Sidecar
  sidecar: {
    title: "Side chat",
    open: "Open side chat",
    close: "Close side chat",
    delete: "Delete side chat",
    deleteConfirm:
      "Are you sure you want to delete this side chat? This action cannot be undone. To simply hide it, use the side chat toggle in the header instead.",
    deleteSuccess: "Side chat deleted",
    deleteFailed: "Failed to delete side chat.",
    addToConversation: "Add to conversation",
    askInSideChat: "Ask in side chat",
    reference: "Reference",
    selectedTextFragment: "{count} selected text fragment",
    selectedTextFragments: "{count} selected text fragments",
    clearReferences: "Clear selected references",
    emptyTitle: "Ask a follow-up",
    emptyDescription: "Ask a follow-up grounded in the referenced text.",
    placeholder: "Ask a deeper follow-up...",
    send: "Send",
    sendFailed: "Failed to send side chat message.",
    noContext: "No context selected",
    continuing: "Continue in this side chat",
    selectionCrossesMessages:
      "Selection spans multiple messages. Select text within a single reply to quote it.",
  },

  // Channels
  channels: {
    title: "Channels",
    connect: "Connect",
    modify: "Modify",
    reconnect: "Reconnect",
    addConnection: "Add connection",
    reconnectForNotifications: "Reconnect for notifications",
    unlinkMyAccount: "Unlink my account",
    accountUnlinked: "Account unlinked",
    channelAdministration: "Channel administration",
    disableChannel: "Disable channel",
    disableTitle: (name: string) => `Disable the ${name} channel?`,
    disableDescription: (name: string) =>
      `This stops the ${name} bot, removes its runtime configuration, and unlinks all accounts connected to it on this server.`,
    adminSetupRequired: "Ask an administrator to configure this channel.",
    providerListUnavailable: "Could not load the list of channels.",
    connectionListUnavailable: "Could not load your connected accounts.",
    runtimeSaved: "Channel settings saved",
    connected: "Connected",
    notConnected: "Not connected",
    pending: "Pending",
    revoked: "Disconnected",
    disabled: "Disabled",
    unconfigured: "Not configured",
    unavailable: "Channel connections are unavailable right now.",
    unavailableShort: "Unavailable",
    setupTitle: (name: string) => `Connect ${name}`,
    setupEditTitle: (name: string) => `Modify ${name}`,
    wechatQr: {
      restart: "Scan again",
      restartHint:
        "Left the bot screen in WeChat? Start again with a new QR code.",
      restartKeepCommand:
        "The command you already copied stays valid until it expires.",
      autoSave: "Your token will be saved automatically after confirmation.",
      verifyTitle: "Enter the code shown in WeChat",
      verifyDescription: "Enter the digits on your phone to finish connecting.",
      verifyLabel: "Pairing code",
      verifySubmit: "Continue connecting",
      verifying: "Verifying…",
      network: "WeChat is temporarily unreachable. Retrying automatically…",
      invalid_response:
        "WeChat returned an unexpected response. Refresh the QR code and try again.",
      verification_rejected:
        "The code did not match. Check the digits on your phone and try again.",
      verification_blocked:
        "Too many incorrect attempts. Wait a moment, then refresh the QR code.",
      already_bound:
        "WeChat says this bot is already linked. Close this dialog and check its connection, or choose a different bot on your phone.",
      saved: "Token saved securely",
      savedDescription:
        "VassilFlow has saved your token on the server and started the WeChat channel.",
      bindTitle: "One more step: link your account",
      bindDescription:
        "Send this command to the bot in WeChat to link it to your VassilFlow account.",
      bindWaiting: "Waiting for your message in WeChat…",
      bindLoading: "Preparing your account connection…",
      bindFailed:
        "Your token is saved, but account binding could not start. Try again.",
      bindExpired:
        "This binding code has expired. Generate a new one; no need to scan again.",
      bindRetry: "Generate binding code",
      copyCommand: "Copy command",
      copied: "Copied",
      copyFailed: "Could not copy. Select and copy the command above.",
      connectedTitle: "WeChat is connected",
      connectedDescription: "You can now send a message to your bot in WeChat.",
      done: "Done",

      login: "Scan QR code",
      manual: "Use token",
      description: "Connect WeChat to your VassilFlow workspace.",
      loading: "Generating QR code…",
      imageTitle: "WeChat login QR code",
      scan: "Scan this code with WeChat, then confirm on your phone.",
      scanned: "Code scanned. Confirm the login on your phone.",
      expired: "This QR code has expired. Generate a new one.",
      failed: "WeChat login failed or was cancelled. Try again.",
      confirmed: "WeChat login confirmed.",
      retry: "Refresh QR code",
      methodLabel: "Connection method",
      tokenTitle: "Connect with a bot token",
      tokenDescription:
        "Paste your existing WeChat iLink bot token to connect.",
      tokenPlaceholder: "Paste your bot token",
      tokenHint:
        "Don’t have a token? Choose Scan QR code to connect with your phone.",
      privacy: "Credentials are saved only on your server.",
      waiting: "Waiting for scan",
      scannedTitle: "Scan complete",
      expiredTitle: "QR code expired",
      failedTitle: "Unable to connect",
    },
    bindingCode: {
      description: (provider: string) =>
        `Send this command to the ${provider} bot to link it to your VassilFlow account.`,
      loading: "Generating a binding code…",
      copy: "Copy command",
      copied: "Copied",
      copyFailed: "Could not copy. Select and copy the command above.",
      expiresAt: (time: string) => `Expires at ${time}`,
      waiting: (provider: string) => `Waiting for your message in ${provider}…`,
      checkConnections:
        "After sending the command, check your connections in Settings.",
      connected: (provider: string) => `${provider} is connected`,
      done: "Done",
      expired: "This binding code has expired.",
      newCode: "Generate a new code",
      failed: "Could not create a binding code.",
      tooManyCodes:
        "Too many unused codes. Use a code you already have or wait about 10 minutes for them to expire.",
      retry: "Try again",
    },
    setupDescription:
      "Enter the values needed by this server process. They are not written to config.yaml.",
    saveAndConnect: "Save and connect",
    saveChanges: "Save changes",
    descriptions: {
      buzz: "Buzz channels and direct messages through your VassilFlow agent.",
      qq: "QQ direct messages and group @mentions over WebSocket.",
      telegram: "Telegram direct messages through your VassilFlow bot.",
      slack: "Slack workspace messages and mentions.",
      discord: "Discord server messages through your VassilFlow bot.",
      feishu: "Feishu and Lark messages through your VassilFlow app.",
      dingtalk: "DingTalk Stream Push messages through your VassilFlow bot.",
      wechat: "WeChat iLink messages through your VassilFlow bot.",
      wecom: "WeCom messages through your VassilFlow AI bot.",
    },
    scheduledUpdates: {
      supported:
        "Scheduled task updates: supported; manage in Notification settings",
      supportedAfterConnect:
        "Scheduled task updates: supported; connect to manage notifications",
      unsupported: "Scheduled task updates: not available for this app yet",
    },
  },

  // Page titles (document title)
  pages: {
    appName: "VassilFlow",
    chats: "Chats",
    newChat: "New chat",
    untitled: "Untitled",
  },

  // Tool calls
  toolCalls: {
    details: "Tool details",
    failed: "Failed",
    scheduleTaskPending: "Scheduled task operation",
    stopScheduledTaskPending: "Pause this scheduled task",
    toolName: "Tool name",
    callId: "Call ID",
    input: "Input",
    result: "Result",
    error: "Error",
    noResult: "No result received",
    emptyResult: "Empty result",
    truncated:
      "Preview truncated; copying includes only the displayed preview.",
    moreSteps: (count: number) => `${count} more step${count === 1 ? "" : "s"}`,
    lessSteps: "Less steps",
    executeCommand: "Execute command",
    presentFiles: "Present files",
    needYourHelp: "Need your help",
    useTool: (toolName: string) => `Use "${toolName}" tool`,
    searchFor: (query: string) => `Search for "${query}"`,
    searchForRelatedInfo: "Search for related information",
    searchForRelatedImages: "Search for related images",
    searchForRelatedImagesFor: (query: string) =>
      `Search for related images for "${query}"`,
    searchOnWebFor: (query: string) => `Search on the web for "${query}"`,
    viewWebPage: "View web page",
    listFolder: "List folder",
    readFile: "Read file",
    writeFile: "Write file",
    clickToViewContent: "Click to view file content",
    writeTodos: "Update to-do list",
    skillInstallTooltip: "Install skill and make it available to VassilFlow",
    browserNavigate: (url: string) => `Open ${url} in browser`,
    browserNavigateGeneric: "Open page in browser",
    browserClick: "Click element in browser",
    browserType: "Type into browser field",
    browserSnapshot: "Read page in browser",
    browserGetText: "Read page text in browser",
    browserBack: "Go back in browser",
    browserScreenshot: "Capture browser screenshot",
    browserClose: "Close browser",
    scheduleTaskCreate: "Scheduled a task",
    scheduleTaskUpdate: "Updated a scheduled task",
    scheduleTaskList: "Checked scheduled tasks",
    scheduleTaskPause: "Paused a scheduled task",
    scheduleTaskResume: "Resumed a scheduled task",
    scheduleTaskDelete: "Deleted a scheduled task",
    scheduleTaskNote: "Saved a note for a scheduled task",
    scheduleTaskTrial: "Started a trial run",
    scheduleTaskGeneric: "Managed scheduled tasks",
    scheduleTaskFailed: "The scheduled task change didn't go through",
    proposeWorkPending: "Propose work",
    proposeWork: "Proposed work",
    proposeWorkFailed: "Could not propose the work",
    tellWorkPending: "Hand your words to the team",
    tellWork: "Handed your words to the team",
    tellWorkFailed: "Could not hand on your words",
    checkWork: "Check the progress of the work",
    stopScheduledTask:
      "Paused this scheduled task (takes effect when this run ends)",
  },

  humanInput: {
    answered: "Answered",
    pending: "Sending...",
    readOnly: "Read only",
    otherLabel: "Other answer",
    otherPlaceholder: "Type another answer...",
    submit: "Submit",
    emptyError: "Enter an answer before submitting.",
    requiredError: "Fill in all required fields before submitting.",
    requiredA11yLabel: "required",
    selectPlaceholder: "Select...",
    answeredValue: (value: string) => `Answered: ${value}`,
    approval: {
      modeLabel: "Tool permissions",
      modeAsk: "Ask",
      modeAuto: "Auto",
      modeFull: "Full access",
      askDescription: "Ask before operations that require approval.",
      autoDescription:
        "Review each operation automatically; ask when risk or authorization needs your decision.",
      fullDescription:
        "Skip operation approvals. Deployment restrictions and account permissions still apply.",
      approveThread: "Allow for this chat",
      approveWeb: "Allow web lookups in this conversation",
      webScope:
        "Covers every search and every address in this conversation. An address that the agent opens can carry text of the conversation. Revoke it under Tool permissions.",
      webGroup: "Web lookups",
      showEach: "Show one by one",
      grantScope:
        "Applies only to this tool with these exact arguments. Revoke from Tool permissions.",
      editArguments: "Edit arguments",
      fullArguments: "Complete arguments",
      invalidArguments:
        "Enter a valid JSON object. The server also validates the tool schema.",
      revokeGrants: "Revoke chat approvals",
      grantsRevoked: "Chat approvals revoked",
      childApproval: "A subagent is waiting for your approval.",
      afterSubagents: "You can answer this one after the subagents finish.",
      title: "Tool approval required",
      description:
        "Review every action before continuing. Long values may be truncated for display, but omitted content still executes in full. Approving will attempt to execute the tool; other execution checks still apply.",
      waiting: "Waiting for approval",
      loading: "Loading approval details...",
      loadFailed:
        "Approval details could not be loaded. This conversation is still waiting for approval; reload the details before continuing.",
      reload: "Reload approval details",
      approve: "Approve",
      reject: "Reject",
      approveAll: "Approve all",
      rejectAll: "Reject all and finish",
      submitDecisions: "Submit decisions",
      reasonLabel: "Rejection reason (optional)",
      reasonPlaceholder: "Tell the agent why it should not run these tools...",
      submitFailed:
        "The approval could not be submitted. Review your decisions and try again.",
      submitTimeout:
        "The approval submission timed out and was stopped. Review your decisions and try again.",
      featureDisabled:
        "Tool approval is now disabled. You can still reject all and finish safely.",
      noPending:
        "This approval is no longer pending. Reload the conversation before retrying.",
    },
  },

  // Subtasks
  uploads: {
    status: {
      pending: "Ready to send",
      uploading: "Uploading…",
      uploaded: "Uploaded",
      failed: "Upload failed",
      cancelled: "Cancelled",
    },
    cancelUpload: "Cancel upload",
    retryUpload: "Retry upload",
    notReady:
      "Attachments are not ready. Retry failed files or remove them, then send again.",
    attachment: "Attachment",
    image: "Image",
    removeAttachment: (filename) => `Remove attachment: ${filename}`,
    uploading: "Uploading...",
    uploadingFiles: "Uploading files, please wait...",
    limitsHint: (maxFiles: number, maxFileSize: string, maxTotalSize: string) =>
      `Add attachments (up to ${maxFiles} files, ${maxFileSize} each, ${maxTotalSize} total). Most regular file types are supported; compress macOS .app bundles first.`,
    filesTooLarge: (files: string, maxFileSize: string) =>
      `Files exceeding the ${maxFileSize} per-file limit were not added: ${files}.`,
    tooManyFiles: (count: number, maxFiles: number) =>
      `${count} file${count === 1 ? " was" : "s were"} not added. You can attach up to ${maxFiles} files at once.`,
    totalSizeTooLarge: (count: number, maxTotalSize: string) =>
      `${count} file${count === 1 ? " was" : "s were"} not added. Attachments can total up to ${maxTotalSize}.`,
  },

  subtasks: {
    subtask: "Subtask",
    executing: (count: number) =>
      `Executing ${count === 1 ? "" : count + " "}subtask${count === 1 ? "" : "s in parallel"}`,
    in_progress: "Running subtask",
    completed: "Subtask completed",
    failed: "Subtask failed",
  },

  // Token Usage
  tokenUsage: {
    title: "Token Usage",
    label: "Tokens",
    input: "Input",
    output: "Output",
    total: "Total",
    view: "Display",
    unavailable:
      "No token usage yet. Usage appears only after a successful model response when the provider returns usage_metadata.",
    unavailableShort: "No usage returned",
    collecting: "Collecting tokens",
    note: "Header totals use persisted thread usage, plus visible in-flight usage while a run is still streaming. Per-turn and debug usage come from currently visible messages only. Totals may differ from provider billing pages.",
    presets: {
      off: "Off",
      summary: "Summary",
      perTurn: "Per turn",
      debug: "Debug",
    },
    presetDescriptions: {
      off: "Hide token usage in the header and conversation.",
      summary: "Show only the current conversation total in the header.",
      perTurn:
        "Show the header total and one token summary per assistant turn.",
      debug: "Show the header total and step-level token debugging details.",
    },
    finalAnswer: "Final answer",
    stepTotal: "Step total",
    sharedAttribution: "Shared across multiple actions in this step",
    subagent: (description: string) => `Subagent: ${description}`,
    startTodo: (content: string) => `Start To-do: ${content}`,
    completeTodo: (content: string) => `Complete To-do: ${content}`,
    updateTodo: (content: string) => `Update To-do: ${content}`,
    removeTodo: (content: string) => `Remove To-do: ${content}`,
  },

  contextUsage: {
    label: "Context",
    title: "Context window",
    badgeAriaLabel: (percentage: string) =>
      `Context window ${percentage}% full`,
    breakdownTitle: "Context composition",
    ringAriaLabel: (percentage: string) =>
      `Context composition, ${percentage}% of the window used`,
    ringAriaLabelNoWindow: (tokens: string) =>
      `Context composition, ${tokens} ${tokens === "1" ? "token" : "tokens"} used`,
    ringAriaLabelEmpty: "Context composition, no data yet",
    usedOfWindow: (used: string, total: string) => `${used} of ${total} used`,
    usedOnly: (used: string) =>
      `${used} ${used === "1" ? "token" : "tokens"} used`,
    remaining: (remaining: string) => `${remaining} remaining`,
    shareOfWindow: "Share of the context window",
    shareOfUsed: "Share of the tokens used",
    empty: "No composition data yet. Send a message and it will be captured.",
    categories: {
      systemPrompt: "System prompt",
      tools: "Tools",
      skills: "Skills",
      memoryContext: "Memory & context",
      conversation: "Conversation",
    },
    subcategories: {
      builtinTools: "Built-in",
      mcpTools: "MCP",
      memory: "Memory",
      taskState: "Task state",
      otherInjection: "System extras",
      conversationMessages: "Messages",
      toolResults: "Tool results",
    },
  },

  // Shortcuts
  workspaceSearch: {
    title: "Search conversations",
    description: "Find conversations and messages, or run a command.",
    placeholder: "Search titles and messages…",
    open: "Search",
    all: "All",
    threads: "Conversations",
    messages: "Messages",
    includeArchived: "Include archived",
    archived: "Archived",
    recent: "Recent conversations",
    searching: "Searching…",
    indexing: "Preparing message search… Results will appear here shortly.",
    unavailable:
      "Message search is unavailable on this installation. You can search conversation titles.",
    unsupported: "Search is unavailable in this view.",
    error: "Search could not finish. Try again.",
    empty: "No matches. Try another keyword or include archived conversations.",
    more: "Show more results",
    retry: "Try again",
    hint: "↑ ↓ to navigate · Enter to open · > for commands",
    user: "You",
    assistant: "Assistant",
    context: "Message context",
    returnToLatest: "Return to latest messages",
    loadingContext: "Loading message context…",
    messageUnavailable:
      "This message is no longer available. Return to the conversation to view its current history.",
    matchedMessage: "Located message",
    earlier: "Earlier messages",
    later: "Later messages",
    untitled: "Untitled conversation",
  },
  shortcuts: {
    searchActions: "Search actions...",
    noResults: "No results found.",
    actions: "Actions",
    keyboardShortcuts: "Keyboard Shortcuts",
    keyboardShortcutsDescription:
      "Navigate VassilFlow faster with keyboard shortcuts.",
    openCommandPalette: "Open Command Palette",
    toggleSidebar: "Toggle Sidebar",
  },

  // Settings
  settings: {
    title: "Settings",
    description: "Adjust how VassilFlow looks and behaves for you.",
    models: {
      connectionSettings: "Connection settings",
      importTitle: "Fetch and add models",
      importDescription:
        "Fetch a provider catalog, select models, then test and add them. Each test may incur provider charges. Only models that pass the streaming tool-call test are enabled.",
      savedConnection: "Use a saved connection",
      newConnection: "New connection",
      fetchModels: "Fetch models",
      searchModels: "Search models…",
      selectVisible: "Select visible",
      clearSelection: "Clear selection",
      alreadyConfigured: "Already configured",
      noCatalogResults:
        "No matching models. Try another search or add a model manually.",
      catalogTruncated:
        "This catalog was limited to 2,000 models or 20 pages. You can still add other model IDs manually.",
      discovery_unsupported:
        "This endpoint does not offer model discovery. Add a model ID manually.",
      discovery_failed:
        "Could not fetch the catalog. Check the connection and try again.",
      importUncertain:
        "Result not confirmed. Retry to check whether this model was saved.",
      importStopped:
        "Stopped. Completed models are saved; retry to reconcile the last request.",
      stopImport: "Stop",
      closeCatalog: "Done",
      catalogCount: (visible, total, selected) =>
        `${visible} / ${total} models · ${selected} selected`,
      testAndAdd: (count) => `Test and add (${count})`,
      title: "Models",
      description:
        "Manage shared models available to users. Models from the server configuration are read-only.",
      adminOnly:
        "Only administrators can manage shared models. This feature is unavailable in demos.",
      add: "Add model",
      loading: "Loading models…",
      failed: "Could not complete the request.",
      reload: "Reload",
      empty: "No models configured.",
      yaml: "Server configuration · read-only",
      enabled: "Enabled",
      disabled: "Disabled",
      conflict: "This name is reserved by the server configuration.",
      edit: "Edit model",
      enable: "Enable",
      disable: "Disable",
      formDescription:
        "Choose a provider and enter its API key and model ID. Testing sends a short streaming tool-call request and may incur provider charges.",
      provider: "Provider",
      name: "Unique name",
      displayName: "Display name",
      endpoint: "Base URL",
      modelId: "Model ID",
      keepKey: "Leave blank to keep the saved key",
      optionalKey: "Optional for endpoints without authentication",
      clearKey: "Remove the saved API key",
      contextWindow: "Context window (optional)",
      maxTokens: "Maximum output tokens (optional)",
      vision: "Supports image input",
      cancel: "Cancel",
      test: "Test connection",
      working: "Working…",
      save: "Save",
      saved: "Model saved",
      success: "Streaming and tool-call test passed.",
      tool_call_missing:
        "The endpoint responded, but did not return a tool call. Check the model’s tool support.",
      connection_failed:
        "Connection test failed. Check the endpoint, credentials, model ID and streaming/tool support.",
      customProvider: "Custom OpenAI-compatible",
      apiKey: "API Key",
      advanced: "Advanced settings",
      providerDefault: "Provider default",
      requiredKey: "Enter the provider API key",
      providerChanged:
        "Connection changed. Enter a new API key; the saved key will not be reused.",
      missing_api_key:
        "This provider requires an API key. Enter a key, or disable the model before clearing its key.",
      authentication_failed:
        "Authentication failed. Check the API key and the provider region or plan.",
      response_limit: "The test response exceeded its safe output limit.",
      revisionConflict:
        "The model changed or its name is reserved. Reload the list and reopen the editor. Your draft has been kept.",
      keyOrCapabilities:
        "Check the API key and capability overrides. Preset models must be disabled before removing their key.",
      invalidModel:
        "Invalid model configuration. Check the provider, model ID and advanced settings.",
    },
    users: {
      title: "User management",
      description:
        "Suspend or restore sign-in for accounts on this deployment. A disabled account is rejected by every authentication surface; its active sessions end immediately.",
      adminOnly:
        "Only administrators can manage users. This feature is unavailable in demos.",
      loading: "Loading users…",
      failed: "Failed to load users.",
      reload: "Reload",
      empty: "No users yet.",
      email: "Email",
      role: "Role",
      status: "Status",
      active: "Active",
      disabled: "Disabled",
      disable: "Disable",
      enable: "Enable",
      updateFailed: "Failed to update the account.",
    },
    sections: {
      models: "Models",
      users: "Users",
      account: "Account",
      appearance: "Appearance",
      channels: "Channels",
      memory: "Memory",
      subagents: "Subagents",
      notification: "Notification",
      harness: "Harness",
      about: "About",
    },
    harness: {
      title: "Harness",
      description:
        "How runs are guarded and checked on this server. The operator sets these in config.yaml.",
      readOnly:
        "Read-only. To change a value, edit config.yaml and restart the Gateway.",
      loadFailed: "Could not load the harness settings.",
      retry: "Retry",
      unavailable: "This server does not report harness settings.",
      on: "On",
      off: "Off",
      rows: {
        progressGuard: "Progress guard",
        stepBudget: "Step budget with a final report",
        compactionRearm: "Compaction re-arm",
        handoffSections: "Hand-off sections in summaries",
        writeCheck: "Syntax check after each write",
        runVerdict: "Run verdict",
        judge: "Judge for subagent reports",
        dataPolicy: "Model data policy",
        harnessSearch: "Improving requests (Harness²)",
        modelRouting: "Automatic model choice",
        autoDelegate: "Delegation outside Ultra mode",
        parallelSubtasks: "Parallel subtasks on the work board",
      },
      parallelSubtasksOff: "One at a time",
      parallelSubtasksValue: (count: number) => `Up to ${count} at a time`,
      rearmOff: "Off (compaction runs at every trigger)",
      rearmValue: (percent: number) => `After the history grows by ${percent}%`,
      dataPolicyAny: "Any configured model",
      dataPolicyLocalOnly: "Local models only",
    },
    memory: {
      title: "Memory",
      description:
        "VassilFlow automatically learns from your conversations in the background. These memories help VassilFlow understand you better and deliver a more personalized experience.",
      empty: "No memory data to display.",
      rawJson: "Raw JSON",
      exportButton: "Export memory",
      exportSuccess: "Memory exported",
      importButton: "Import memory",
      importConfirmTitle: "Import memory?",
      importConfirmDescription:
        "This will overwrite your current memory with the selected JSON backup.",
      importFileLabel: "Selected file",
      importInvalidFile:
        "Failed to read the selected memory file. Please choose a valid JSON export.",
      importSuccess: "Memory imported",
      manualFactSource: "Manual",
      addFact: "Add fact",
      addFactTitle: "Add memory fact",
      editFactTitle: "Edit memory fact",
      addFactSuccess: "Fact created",
      editFactSuccess: "Fact updated",
      clearAll: "Clear all memory",
      clearAllConfirmTitle: "Clear all memory?",
      clearAllConfirmDescription:
        "This will remove all saved summaries and facts. This action cannot be undone.",
      clearAllSuccess: "All memory cleared",
      factDeleteConfirmTitle: "Delete this fact?",
      factDeleteConfirmDescription:
        "This fact will be removed from memory immediately. This action cannot be undone.",
      factDeleteSuccess: "Fact deleted",
      factContentLabel: "Content",
      factCategoryLabel: "Category",
      factConfidenceLabel: "Confidence",
      factContentPlaceholder: "Describe the memory fact you want to save",
      factCategoryPlaceholder: "context",
      factConfidenceHint: "Use a number between 0 and 1.",
      factSave: "Save fact",
      factValidationContent: "Fact content cannot be empty.",
      factValidationConfidence: "Confidence must be a number between 0 and 1.",
      noFacts: "No saved facts yet.",
      summaryReadOnly:
        "Summary sections are read-only for now. You can currently add, edit, or delete individual facts, or clear all memory.",
      memoryFullyEmpty: "No memory saved yet.",
      factPreviewLabel: "Fact to delete",
      searchPlaceholder: "Search memory",
      filterAll: "All",
      filterFacts: "Facts",
      filterSummaries: "Summaries",
      noMatches: "No matching memory found.",
      markdown: {
        overview: "Overview",
        userContext: "User context",
        work: "Work",
        personal: "Personal",
        topOfMind: "Top of mind",
        cognitiveStyle: "Thinking style",
        historyBackground: "History",
        recentMonths: "Recent months",
        earlierContext: "Earlier context",
        longTermBackground: "Long-term background",
        updatedAt: "Updated at",
        facts: "Facts",
        empty: "(empty)",
        table: {
          category: "Category",
          confidence: "Confidence",
          confidenceLevel: {
            veryHigh: "Very high",
            high: "High",
            normal: "Normal",
            unknown: "Unknown",
          },
          content: "Content",
          source: "Source",
          unknown: "Unknown",
          createdAt: "CreatedAt",
          view: "View",
        },
      },
    },
    appearance: {
      themeTitle: "Theme",
      themeDescription:
        "Choose how the interface follows your device or stays fixed.",
      system: "System",
      light: "Light",
      dark: "Dark",
      systemDescription: "Match the operating system preference automatically.",
      lightDescription: "Bright palette with higher contrast for daytime.",
      darkDescription: "Dim palette that reduces glare for focus.",
      languageTitle: "Language",
      languageDescription:
        "Choose the interface language and preferred language for replies.",
    },
    tools: {
      adminRequired: "Admin privileges are required to manage MCP tools.",
      empty: "No MCP tools configured.",
      addServer: "Add server",
      addServerDescription:
        "Paste the JSON definition published by the MCP server. Both a bare server map and one wrapped in `mcpServers` are accepted. Existing names must be changed through Edit.",
      addServerPlaceholder: `{
  "mcpServers": {
    "my-server": {
      "command": "npx",
      "args": ["-y", "@my-org/my-mcp-server"]
    }
  }
}`,
      serverDefinitionLabel: "MCP server JSON definition",
      definitionEmpty: "Paste an MCP server definition.",
      definitionInvalidJson: "Enter valid JSON.",
      definitionRootNotObject:
        "Enter a JSON object describing one or more MCP servers.",
      definitionNoServers: "No MCP server was found in the definition.",
      definitionServerNotObject:
        'The configuration for server "{name}" must be a JSON object.',
      editServer: "Edit MCP server",
      editServerDescription:
        'Edit the complete JSON definition for "{name}". The server name is fixed; add a new server and remove this one to rename it.',
      editSingleServer: "Edit exactly one MCP server at a time.",
      editServerNameMismatch:
        'Keep the existing server name "{name}" while editing.',
      serverAlreadyExists:
        'MCP server "{name}" already exists. Use Edit instead.',
      removeServer: "Remove MCP server",
      removeServerDescription:
        'Remove "{name}" from the MCP configuration? Its tools stop being available to agents.',
      unnamedServer: "(empty name)",
    },
    subagents: {
      title: "Subagents",
      description:
        "Reusable workers that the Lead Agent and permitted Custom Agents can delegate bounded tasks to.",
      executionNote:
        "Each invocation starts a fresh temporary context with no persistent chat or memory and cannot ask the user follow-up questions. A system prompt changes behavior; tools and skills grant actual capabilities.",
      adminNote:
        "You can view the catalog. Only administrators can add, edit, enable, or delete subagents.",
      create: "Add subagent",
      empty: "No subagents are available.",
      sourceBuiltin: "Built-in",
      sourceConfig: "config.yaml",
      sourceManaged: "Managed",
      conflict: "Name conflict — excluded from runtime",
      overridden: "Some runtime values are overridden by config.yaml",
      createTitle: "Add managed subagent",
      editTitle: "Edit managed subagent",
      name: "Name",
      nameHint: "Use letters, numbers, and hyphens only.",
      displayName: "Display name",
      descriptionLabel: "Delegation description",
      systemPrompt: "System prompt",
      model: "Model",
      inheritModel: "Inherit from caller",
      tools: "Allowed tools (comma-separated)",
      skills: "Skills (comma-separated)",
      listModeAll: "Inherit all available",
      listModeNone: "Allow none",
      listModeSelected: "Allow selected names",
      listNamesPlaceholder: "Comma-separated names",
      maxTurns: "Maximum turns",
      timeout: "Timeout (seconds)",
      created: "Subagent created",
      saved: "Subagent saved",
      deleted: "Subagent deleted",
      deleteConfirm:
        "Delete this managed subagent? Custom Agents may keep referencing its name, and recreating the same name will reconnect those bindings. This cannot be undone.",
      bindingTitle: "Subagent access",
      bindingDescription:
        "Choose which subagents this Custom Agent may invoke. This is enforced by the server.",
      allAllowed: "All enabled subagents",
      noneAllowed: "No subagents",
      selectedAllowed: "Selected subagents",
      missing: "Missing or unavailable; deselect to remove",
    },
    channels: {
      title: "Channels",
      description:
        "Connect IM accounts that can send messages to VassilFlow from outside the browser.",
      disabled:
        "Channel connections are not enabled on this server. Ask an administrator to enable channel_connections.",
    },
    integrations: {
      title: "Integrations",
      description:
        "Connect third-party tools and work platforms so agents can use them directly.",
      refresh: "Refresh",
      install: "Install",
      reinstall: "Reinstall",
      installing: "Installing...",
      ready: "Ready",
      pending: "Pending",
      available: "Available",
      unavailable: "Unavailable",
      connected: "Connected",
      loadFailed: "Failed to load integration status",
      adminRequired: "Admin privileges are required to install integrations.",
      lark: {
        title: "Lark / Feishu CLI",
        description:
          "Install the official Lark/Feishu agent skills and let agents use Lark after authorization.",
        skillPack: "Skill pack",
        gatewayCli: "Gateway CLI",
        auth: "Auth",
        sandboxRuntime: "Sandbox runtime",
        sandboxRuntimeInitContainer: "Provisioned by init container",
        sandboxRuntimeBroker: "Provisioned by broker sidecar",
        sandboxRuntimeGatewayDownload: "Provisioned by Gateway",
        sandboxRuntimeNotReady:
          "Not ready — lark-cli may be missing at chat time",
        notInstalled: "Not installed",
        skillsInstalled: (installed, expected) =>
          `${installed}/${expected} skills installed`,
        installedVersion: (version) => `Installed: ${version}`,
        updateAvailable: (version) =>
          `Update available: ${version} — admin reinstall updates the managed Gateway CLI and skill pack`,
        runtimeVersionMismatch:
          "Skill pack version differs from the Gateway runtime lark-cli; admin reinstall attempts to update the managed Gateway CLI and realign the skill pack",
        authNotConfigured: "Not connected",
        authConfigured: "Credentials configured (not live-verified)",
        authConfiguredFor: (user) =>
          `${user} · credentials configured (not live-verified)`,
        connect: "Connect Lark",
        authStarting: "Opening connection link...",
        checkingConnection: "Checking connection...",
        connectedAction: "Reconnect Lark",
        requestPermissions: "Request permissions",
        alreadyConnected:
          "Lark is already connected. If authorization expires, refresh the status and reconnect.",
        changeAppButton: "Change Lark app",
        changeAppTitle: "Switch to a different Lark app",
        changeAppDescription:
          "Point your VassilFlow account at a different Lark/Feishu app. This only affects your account; other users are not changed.",
        changeAppIdLabel: "App ID",
        changeAppSecretLabel: "App Secret",
        changeAppAuthResetNote:
          "Switching revokes the previous app's authorization. You will authorize the new app next.",
        changeAppSubmit: "Switch app",
        changeAppReRegister: "Re-register in browser",
        changeAppSwitched:
          "Lark app switched. Reconnect to authorize the new app.",
        brandFeishu: "Feishu",
        brandLark: "Lark",
        connectionStarted: "Connection link opened",
        connectionReady: "Connection is ready. Opening authorization...",
        authStarted:
          "Authorization page opened. VassilFlow will detect completion automatically.",
        authorizationStillPending:
          'Authorization is not complete yet. Finish it in the browser; VassilFlow keeps checking automatically. You can click "I completed authorization" if the page does not update.',
        permissionTitle: "Authorization scope",
        permissionDescription:
          "By default, VassilFlow only completes the base sign-in and does not request any business permissions. Select the domains you need here; connected users can re-authorize to add more (scopes accumulate).",
        authDomains: {
          calendar: {
            label: "Calendar",
            description:
              "Events, free/busy, RSVP, and meeting-room scheduling.",
          },
          im: {
            label: "Messenger",
            description:
              "Send/reply messages, manage group chats, search history, download media.",
          },
          docs: {
            label: "Docs",
            description: "Create, read, update, and search documents.",
          },
          drive: {
            label: "Drive",
            description:
              "Upload/download files, search docs & wiki, manage comments.",
          },
          sheets: {
            label: "Sheets",
            description: "Read, write, append, find, and export spreadsheets.",
          },
          base: {
            label: "Base",
            description:
              "Bitable tables, fields, records, views, dashboards, and workflows.",
          },
          wiki: {
            label: "Wiki",
            description: "Knowledge spaces, nodes, and wiki documents.",
          },
          task: {
            label: "Tasks",
            description:
              "Tasks, task lists, subtasks, comments, and reminders.",
          },
          mail: {
            label: "Mail",
            description:
              "Browse, search, read, send, reply, forward, and manage drafts.",
          },
          vc: {
            label: "Meetings",
            description: "Meeting records, minutes artifacts, and recordings.",
          },
          minutes: {
            label: "Minutes",
            description: "Meeting minutes content and transcripts.",
          },
          note: {
            label: "Notes",
            description: "Meeting notes and related content.",
          },
          slides: {
            label: "Slides",
            description: "Presentations and slide content.",
          },
          markdown: {
            label: "Markdown",
            description:
              "Create, fetch, patch, and overwrite Drive-native .md files.",
          },
          mindnotes: {
            label: "Mind notes",
            description: "Mind notes content.",
          },
          contact: {
            label: "Contacts",
            description: "Look up users by name/email/phone and read profiles.",
          },
          approval: {
            label: "Approval",
            description:
              "Query and act on approval tasks; cancel and CC instances.",
          },
          attendance: {
            label: "Attendance",
            description: "Query personal attendance check-in records.",
          },
          okr: {
            label: "OKR",
            description:
              "Objectives, key results, alignments, indicators, and progress.",
          },
          event: {
            label: "Events",
            description: "Subscribe to and consume real-time platform events.",
          },
          apps: {
            label: "Apps",
            description:
              "Create Spark/Miaoda apps, publish sites, and manage access scope.",
          },
          all: {
            label: "All",
            description:
              "Request every business domain supported by lark-cli. Use this only when the missing permission is unclear.",
          },
        },
        customScopeLabel: "Exact OAuth scope",
        customScopePlaceholder: "For example calendar:calendar.event:read",
        customScopeDescription:
          "Advanced: if an error reports a missing scope, paste it here. Examples: calendar:calendar.event:read, calendar:calendar.free_busy:read.",
        openConnectionLinkTitle: "Continue connecting Lark",
        openConnectionLinkDescription:
          "The first connection needs one browser confirmation from Lark. Open the link below and finish the prompt, then return here to continue authorization.",
        openAuthLinkTitle: "Authorize Lark in your browser",
        openAuthLinkDescription:
          "Open the link below to authorize. VassilFlow keeps checking automatically and will save the connection after approval.",
        waitingAuthTitle: "Waiting for Lark authorization",
        waitingAuthDescription:
          "Finish authorization in the browser page that just opened. VassilFlow will update this panel automatically; the button below is only a fallback.",
        openAuthLink: "Open link",
        copyAuthLink: "Copy link",
        completeAuth: "I completed authorization",
        continueAuth: "I completed browser confirmation, continue",
        preparingAuthorization: "Preparing authorization...",
        completingAuth: "Checking...",
        authExpiresIn: (seconds) =>
          `This link expires in about ${seconds} seconds.`,
        installingTitle: "Installing official skill pack",
        installingDescription:
          "This usually finishes within 30 seconds; slower networks may take about 1 minute. The status refreshes automatically when installation completes.",
        installNextTitle: "Install the official skill pack first",
        installNextDescription:
          "After installation, /lark-doc, /lark-im, /lark-sheets and related skills appear in the skill index.",
        cliNextTitle: "Install Gateway CLI",
        cliNextDescription:
          "The skill pack is installed, but the Gateway cannot find lark-cli. Admin reinstall attempts to download the managed Gateway CLI; offline deployments can use an image with @larksuite/cli built in.",
        configuredTitle: "Lark credentials are configured locally",
        configuredDescription:
          "Credentials are present, but their current validity has not been checked with Lark. Reconnect to refresh and live-verify authorization.",
        connectedTitle: "Lark authorization is live-verified",
        connectedDescription:
          "The current user's authorization was verified with Lark during this connection flow. Reconnect whenever you need to refresh it or add permissions.",
        authNextTitle: "Complete browser authorization next",
        authNextDescription:
          "Click “Connect Lark”; VassilFlow checks the current status first and opens browser authorization only when disconnected or expired.",
      },
    },
    skills: {
      diagnosticsTitle: "Could not load",
      diagnosticsScope:
        "Only YAML syntax errors in your own custom skills are shown. After correcting a SKILL.md file, reload skills. Missing frontmatter, metadata validation errors, and unreadable or non-UTF-8 files are not reported. Shared and externally linked packages are excluded.",
      diagnosticsInvalid: "Invalid YAML frontmatter.",
      diagnosticsQuote: "Quote values containing a colon followed by a space.",
      diagnosticsRefresh: "Reload skills",
      diagnosticsRefreshing: "Reloading skills…",
      diagnosticsFailed:
        "Could not check custom skills for YAML errors. Reload to try again.",
      diagnosticsReloadFailed: "Could not reload skills. Try again.",
      exportPrevious: "Previous 50 files",
      exportNotices: {
        skill_export_yaml_alias:
          "YAML aliases are not supported for export. Replace aliases with explicit values in SKILL.md.",
        skill_export_yaml_complexity:
          "The YAML declarations are too deeply nested or complex to export.",
        skill_export_invalid_declaration:
          "A malformed credential declaration was omitted; inspect SKILL.md.",
        skill_export_link: "Linked files or directories cannot be exported.",
        skill_export_unsupported_node:
          "Only ordinary files and directories are supported; hard links and special files cannot be exported.",
        skill_export_invalid_path:
          "This path is not portable or conflicts with another path.",
        skill_export_nested_skill:
          "Nested SKILL.md files are not accepted by the installer.",
        skill_export_executable_binary:
          "Executable binaries are not accepted by the installer.",
        skill_export_invalid_frontmatter:
          "SKILL.md must have valid declarations and its name must match the skill folder.",
        skill_export_sensitive_filename:
          "This filename may contain local credentials or repository metadata.",
        skill_export_platform_declarations:
          "Configure the declared tools and credentials in the destination environment.",
      },
      exportSkill: "Export",
      exportTitle: "Export skill",
      exportDescription: "Download the currently saved skill as a .skill file.",
      exportLoading: "Preparing file list…",
      exportFiles: "Files",
      exportDirectories: "Directories",
      exportSize: "Uncompressed size",
      exportContents: "Package contents",
      exportMore: "Next 50 files",
      exportRequirements: "Declared requirements",
      exportCompatibility: "Compatibility",
      exportTools: "Allowed tools",
      exportSecrets: "Credential names",
      exportOptional: "optional",
      exportRequired: "required",
      exportUndeclared: "Not declared",
      exportNone: "None",
      exportScope:
        "Includes all files inside this skill. Account settings, conversations and history outside the skill folder are excluded. Configure tools and credentials again on the destination.",
      exportWarnings: "Check package contents",
      exportWarningDescription:
        "These notices are based on filenames and declarations. Secrets written inside package files are included unchanged. This is not a security scan.",
      exportBlocked: "This package cannot be exported",
      exportDownload: "Download .skill",
      exportDownloading: "Preparing download…",
      exportHandedOff: "File handed to your browser for download.",
      exportChanged:
        "The skill changed. Refresh the file list before downloading.",
      exportRefresh: "Refresh file list",
      exportFailed: "Could not export this skill. Try again.",
      exportBusy: "Two exports are active. Try again shortly.",
      exportTimeout: "Preparing the package timed out. Try again shortly.",
      exportLimit: "The package exceeds an export limit.",
      exportNotFound:
        "This custom skill no longer exists. Refresh the skill list.",
      createSkill: "Create skill",
      emptyTitle: "No agent skill yet",
      emptyDescription:
        "Put your agent skill folders under the `/skills/custom` folder under the root folder of VassilFlow.",
      emptyButton: "Create Your First Skill",
      adminRequired: "Admin privileges are required to manage agent skills.",
      installAdminRequired:
        "Admin privileges are required to install agent skills.",
      installFromFile: "Install .skill",
      installingArchive: "Installing...",
      invalidArchive: "Choose a file with the .skill extension.",
      archiveTooLarge: "The skill archive must be 100 MiB or smaller.",
      installFailed: "Failed to install the skill archive.",
    },
    notification: {
      title: "Notification",
      description:
        "VassilFlow only sends a completion notification when the window is not active. This is especially useful for long-running tasks so you can switch to other work and get notified when done.",
      requestPermission: "Request notification permission",
      deniedHint:
        "Notification permission was denied. You can enable it in your browser's site settings to receive completion alerts.",
      testButton: "Send test notification",
      testTitle: "VassilFlow",
      testBody: "This is a test notification.",
      notSupported: "Your browser does not support notifications.",
      disableNotification: "Disable notification",
      channels: {
        title: "Scheduled task notifications",
        description:
          "Choose which connected apps receive scheduled task updates. Turning these off does not affect chatting. Pending notifications and retries are cancelled, and turning them back on does not resend old updates. Notifications already being delivered may still arrive.",
        providers: {
          feishu: "Feishu / Lark",
          wecom: "WeCom",
          wechat: "WeChat",
          qq: "QQ",
        },
        toggleLabel: (provider: string) =>
          `${provider} scheduled task notifications`,
        eventsTitle: "Task & goal run notifications",
        eventsDescription:
          "Optional IM reminders for ordinary web or background task runs and goals on your enabled apps above (off by default).",
        events: {
          run_completed: "Task or goal completed",
          run_failed: "Task or goal failed",
          human_input_requested: "Needs your input",
        },
        eventToggleLabel: (event: string) => `${event} notifications`,
        loading: "Loading notification preferences…",
        saving: "Saving…",
        loadFailed:
          "Could not load notification preferences. Please try again.",
        saveFailed:
          "Could not save this change. The previous setting is still shown; please try again.",
        unavailable:
          "This service does not support notification preferences yet.",
        empty:
          "Connect an app that supports scheduled task notifications in Settings → Channels.",
        retry: "Retry",
      },
    },
    account: {
      profileTitle: "Profile",
      email: "Email",
      role: "Role",
      ssoProvider: "SSO",
      changePasswordTitle: "Change Password",
      changePasswordDescription: "Update your account password.",
      ssoPasswordDescription: "Password is managed by your SSO provider.",
      ssoPasswordMessage:
        "This account signs in with {provider}, so VassilFlow cannot manage or change its password here. Use your SSO provider's account settings instead.",
      currentPassword: "Current password",
      newPassword: "New password",
      confirmNewPassword: "Confirm new password",
      passwordMismatch: "New passwords do not match",
      passwordTooShort: "Password must be at least 8 characters",
      passwordChangedSuccess: "Password changed successfully",
      networkError: "Network error. Please try again.",
      updating: "Updating...",
      updatePassword: "Update Password",
      signOut: "Sign Out",
    },
    acknowledge: {
      emptyTitle: "Acknowledgements",
      emptyDescription: "Credits and acknowledgements will show here.",
    },
  },
  login: {
    signInTitle: "Sign in to your account",
    createAccountTitle: "Create a new account",
    email: "Email",
    emailPlaceholder: "you@example.com",
    password: "Password",
    passwordPlaceholder: "•••••••",
    rememberMe: "Keep me signed in",
    rememberMeDescription:
      "Keep this browser session when possible. VassilFlow stores only your email, never your password.",
    pleaseWait: "Please wait...",
    signIn: "Sign In",
    createAccount: "Create Account",
    createAdminAccount: "Create admin account",
    adminSetupRequiredTitle: "Administrator setup is required",
    adminSetupRequiredDescription:
      "VassilFlow needs an administrator account before new regular accounts can be created.",
    orContinueWith: "Or continue with",
    ssoHint:
      "If your account uses single sign-on, sign in with the option below instead.",
    continueWith: (provider: string) => `Continue with ${provider}`,
    noAccountSignUp: "Don't have an account? Sign up",
    haveAccountSignIn: "Already have an account? Sign in",
    backToHome: "← Back to home",
    networkError: "Network error. Please try again.",
    serviceUnavailableTitle: "Service temporarily unavailable",
    serviceUnavailableDescription:
      "The Gateway is taking too long to respond. Check that it is running, then try again.",
    retry: "Try again",
    authFailed: "Authentication failed.",
    errors: {
      sso_failed: "SSO login failed. Please try again or use email login.",
      sso_cancelled: "SSO login was cancelled.",
      sso_account_exists:
        "An account with this email already exists. Please sign in with your password or contact your administrator.",
      sso_not_allowed:
        "SSO login is not allowed for your account. Contact your administrator.",
      account_disabled:
        "This account has been disabled. Contact your administrator.",
      invalid_email: "Please enter a valid email address.",
      password_too_short: "Password must be at least 6 characters.",
      registration_password_too_short:
        "Password must be at least 8 characters.",
    },
  },
  improve: {
    emptyDescription:
      "Pick a conversation and a request that matters. The conversation stays as it is until you accept a result.",
    groups: { waiting: "Waiting for you", active: "Running", done: "Finished" },
    search: "Search requests",
    noMatches: "No request matches.",
    from: (title) => `From “${title}”`,
    sourceDeleted: "Conversation deleted",
    tokensUsed: (tokens) => `${tokens} tokens`,
    elapsed: (duration) => `running for ${duration}`,
    compare: "Compare and pick",
    menu: (title) => `Actions for ${title}`,
    remove: {
      action: "Delete",
      title: (name, count) =>
        count === 1 ? `Delete “${name}”?` : `Delete ${count} finished entries?`,
      body: "Its results, file copies and runs are lost, and so are the earlier versions of files that an accepted result replaced. The conversation, the accepted files and the lesson stay. This cannot be undone.",
      confirm: (count) => (count === 1 ? "Delete" : `Delete ${count} entries`),
      removing: (done, total) => `Deleting ${done}/${total}…`,
      removed: (count) =>
        `${count} ${count === 1 ? "entry" : "entries"} deleted.`,
      failed: "Not deleted:",
      clearDone: "Delete finished",
    },
    lessons: {
      title: (count) => `What was learned (${count})`,
      hint: "Later improvements in the same project read these lessons when they write instructions. Ordinary chats do not get them.",
      from: "From the request",
    },
    name: "Improve requests",
    action: "Improve this request",
    actionHint:
      "Improve this request: run it several times on copies of the files and get a better result to review",
    description:
      "The agent runs one request several times on copies of a conversation's files, improves its own instructions from what it saw and offers you the last result.",
    disabledTitle: "Improving requests is off",
    disabledDescription:
      "An administrator turns it on with harness_search.enabled in config.yaml. It needs the local sandbox.",
    loadFailed: "Could not load this page.",
    retry: "Retry",
    notFound: "This entry does not exist or belongs to another user.",
    newRequest: "Improve a request",
    emptyTitle: "No requests improved yet",
    listLabel: "Improved requests",
    started: (time) => `Started ${time}`,
    statuses: {
      accepted: "Accepted",
      declined: "Not used",
      ready: "Result ready",
      queued: "Waiting to start",
      running: "Working",
      no_result: "No result",
      selection_failed: "Needs your choice",
      budget_exhausted: "Limit reached",
      base_failed: "First run failed",
      interrupted: "Interrupted",
      cancelled: "Stopped",
      failed: "Failed",
    },
    start: {
      description:
        "The agent runs the request several times on copies of the files and gives you the results to pick from. The conversation stays as it is until you accept one. You can leave the page while it works.",
      taskHint:
        "Give every detail: the runs see the conversation's files but not its earlier messages.",
      chatSearch: "Search conversations",
      chatNoMatch: "No conversation matches.",
      chatOtherAgent: "Uses its own agent, which does not work here yet",
      chatChange: "Change",
      noChats:
        "You have no saved conversation yet. Start a chat first, then come back.",
      level: "Level",
      levels: {
        quick: {
          name: "Economical",
          hint: (runs) =>
            `${runs} runs, about 5 times the cost of one chat reply`,
        },
        thorough: {
          name: "Thorough",
          hint: (runs) => `${runs} runs, one more round of fixes, costs more`,
        },
      },
      customLevel: "Your own choice from the advanced settings is in use.",
      advanced: "Advanced settings",
      busyOwn:
        "Another request of yours is running. The server works on one at a time.",
      busyOther:
        "The server is working on another user's request, one at a time. You can start when that is done.",
      openRunning: "Open the running one",
      chat: "Conversation",
      chatsFailed: "Could not load your conversations.",
      task: "Request",
      taskPlaceholder: "Say what you want, with every detail that matters",
      size: "Size",
      sizeOption: (k, runs) => `${k} (${runs} runs)`,
      sizeHint: "A larger size tries more improvements and costs more.",
      mode: "How to improve",
      modes: {
        parallel: "Side by side",
        sequential: "One after another",
        focused: "Settle the differences",
      },
      modeHints: {
        parallel:
          "Several independent improvements are tried, and the best result is picked.",
        sequential:
          "Each round improves the instructions of the round before it.",
        focused:
          "Fewer sessions: the plain runs are compared with each other, and each round settles what they disagree on.",
      },
      profile: "Method",
      profiles: { reference: "As published", optimized: "Compare everything" },
      profileHints: {
        reference:
          "The published method: only the results of the combined improvements can be offered.",
        optimized:
          "Every whole result takes part in the choice, those of the agent as it is too.",
      },
      files: "Files the result must hold",
      filesHint:
        "Optional, separated by commas. Without them the server reads them from the request.",
      tokenCap: "Token limit",
      tokenCapHint:
        "Optional, for the whole work. At the limit it stops and keeps what is finished.",
      tokenCapNone: "No limit",
      editorModel: "Model that improves the instructions",
      editorModelDefault: "Default",
      editorModelHint:
        "By default the model of the request, unless the administrator set another one.",
      runModel: (model) =>
        `The request runs with this chat's settings: ${model}.`,
      runModelAutomatic: "the server chooses the model",
      costTitle: "What this costs",
      costRuns: (count) => `${count} full runs of the request`,
      costEditing: (count) =>
        `${count} sessions that write better instructions`,
      costPicking: (count) =>
        `${count} ${count === 1 ? "session" : "sessions"} to pick the best result`,
      costClosing: (count) =>
        `${count} ${count === 1 ? "session" : "sessions"} to note what was learned`,
      submit: "Start",
      submitting: "Starting…",
      failed: "Could not start.",
    },
    request: "Request",
    openChat: "Open the conversation",
    startAgain: "Start again",
    progress: {
      title: "Work in progress",
      note: "You can leave this page; the work goes on. The conversation does not change.",
      count: (done, total) => `${done} of ${total} steps finished`,
      phases: {
        plain: "Run the request with the agent as it is",
        edit: "Write better instructions from what those runs showed",
        try: "Run the request with each improvement",
        combine: "Combine the improvements",
        final: "Run the request with the combined improvements",
        choose: "Pick the best result",
        learn: "Note what was learned",
      },
      finished: "Finished",
      current: "Now",
      waiting: "Waiting",
      readyEarly:
        "The result is ready and you can decide now. Only the closing note is still being written.",
      stop: "Stop",
      stopping: "Stopping…",
      stopped: "The work was stopped.",
      stopFailed: "Could not stop the work.",
    },
    decision: {
      acceptedTitle: "This result is in the conversation",
      acceptedBody: (run, files) =>
        files === 0
          ? `The request and the answer were added (${run}). No files changed.`
          : `The request and the answer were added, and ${files} ${files === 1 ? "file was" : "files were"} updated (${run}).`,
      declinedTitle: "You kept the conversation as it was",
      declinedBody: "Nothing was added to it. You can still read the results.",
    },
    failures: {
      selection_failed: {
        title: "No result was picked",
        body: "The session that compares the results gave no usable answer. Nothing is offered in its place. Compare the whole results below and pick one yourself.",
      },
      no_result: {
        title: "The improved runs left no whole result",
        body: "They left nothing, or the server found the result unfinished or broken, so nothing is offered. You can still look at what they left.",
      },
      budget_exhausted: {
        title: "A limit was reached",
        body: "The work reached its limit on time, tokens or model calls before an improved result was ready.",
      },
      base_failed: {
        title: "The first run did not work",
        body: "The agent could not do anything with the request, so there was nothing to improve. Check the model and the request, then start again.",
      },
      interrupted: {
        title: "The server restarted during the work",
        body: "The work does not resume. Start again if you still want an improved result.",
      },
      cancelled: {
        title: "You stopped the work",
        body: "It ended before an improved result was ready.",
      },
      failed: {
        title: "The work ended with an error",
        body: "No improved result is available.",
      },
    },
    chatUnchanged: "The conversation was not changed.",
    plainUsable:
      "A run of the agent as it is did finish, and you can still use its result below.",
    serverMessage: "Message from the server",
    results: {
      fullRequest: "Full request",
      why: "Why this result is offered",
      letter: (letter, run) => `${letter}: ${run}`,
      compareWith: "Compare with",
      pickFirst: "Result",
      view: "View",
      preview: "Preview",
      changes: "Changes",
      missingFile: "This result does not have or change this file.",
      deletedFile: "This result deletes this file.",
      accept: "Use the offered result",
      acceptPlain: "Use the one without improvements",
      acceptRun: (run) => `Use “${run}”`,
      acceptHint:
        "The request, the answer and the changed files go into the conversation. You can accept one result.",
      sourceDeleted:
        "The conversation was deleted, so it cannot take a result any more. You can still view and download the files.",
      title: "Results",
      offered: "Offered result",
      offeredUnchangedHint:
        "No improvement was kept, so this run used the agent's usual instructions.",
      plain: "Without improvements",
      acceptAnyway: "Use it although it is not whole",
      acceptAnywayTitle: "Use a result that is not whole?",
      acceptAnywayBody:
        "The server found it unfinished or broken. Its files go into the conversation as they are. Look at the points on the card first.",
      accepting: "Adding…",
      acceptedToast: "The result is in the conversation.",
      acceptFailed: "Could not use this result.",
      decline: "Keep the conversation as it is",
      declineTitle: "Use none of these results?",
      declineBody:
        "The conversation stays as it is. You can still read the results, but you cannot accept one later.",
      declining: "Saving…",
      declineFailed: "Could not save your decision.",
    },
    conflict: {
      title: "Nothing was written",
      body: "These files changed in the conversation after the work started, and the result changes them in another way:",
      advice:
        "Start again from the current files, or take what you need from the result below by hand.",
    },
    cost: {
      title: "What it has cost",
      summary: (total, toResult) =>
        `${total} tokens in all, ${toResult} of them until the result was ready.`,
      role: "Role",
      runs: "Runs",
      calls: "Model calls",
      roles: {
        executor: "Doing the request",
        inv: "Better way of working",
        dom: "Subject knowledge",
        compose: "Combining",
        select: "Picking the result",
        reflect: "Noting the lesson",
      },
      incomplete:
        "Some calls reported no usage, so the real numbers are higher.",
      failedCalls: (count) =>
        `${count} model ${count === 1 ? "call" : "calls"} failed.`,
      fallback: (label) => `Not what was asked for in ${label}:`,
    },
    run: {
      file: "File",
      fileCount: (count) => `${count} ${count === 1 ? "file" : "files"}`,
      checks: "Checks by the server",
      names: {
        plain: (index, k) =>
          k > 1 ? `Agent as it is, run ${index}` : "Agent as it is",
        habits: (index, k) =>
          k > 1
            ? `Trial: better way of working ${index}`
            : "Trial: better way of working",
        subject: (index, k) =>
          k > 1
            ? `Trial: more subject knowledge ${index}`
            : "Trial: more subject knowledge",
        final: (index, k) =>
          k > 1 ? `Combined improvements ${index}` : "Combined improvements",
      },
      products: {
        valid: "Whole",
        partial: "Unfinished",
        invalid: "Has errors",
        none: "Nothing left",
      },
      verified: "Whole, checks passed",
      problems: {
        run_ended: "The run did not end normally.",
        stopped_early: "The run stopped at a limit.",
        missing_file: "A required file is missing:",
        unchanged_file: "A required file was not changed:",
        no_file: "The request asks for a file and there is none.",
        no_answer: "There is no answer.",
        empty_file: "A file is empty:",
        broken_file: "A file cannot be read as what it is:",
        checks_failed: "The server's checks found errors.",
      },
      answer: "Answer",
      noAnswer: "This run ended without an answer in the chat.",
      noResult: "This run left no result.",
      fileStatuses: { added: "Added", changed: "Changed", deleted: "Deleted" },
      openFile: (path) => `Open ${path}`,
      noDiff: "No comparison: the file is not text or is very large.",
      diffCut: "The comparison ends here. Open the file to see all of it.",
      checkedFiles: (written, checked, failing) =>
        `Files written: ${written}. Syntax checked: ${checked}. With errors: ${failing}.`,
      tests: (passed, failed) =>
        `Test runs along the way: ${passed} passed, ${failed} failed.`,
      partial: (written) =>
        `The run stopped early after changing ${written} ${written === 1 ? "file" : "files"}, so the work may be incomplete.`,
      endings: {
        success: "The run finished normally.",
        error: "The run ended with an error.",
        timeout: "The run took too long and was stopped.",
        interrupted: "The run was stopped before the end.",
        waiting_for_input: "The run stopped to ask a question.",
      },
      stopReason: (reason) => `Stop reason: ${reason}`,
      tokens: "Tokens",
      time: "Time",
      unknown: "Unknown",
      loadFailed: "Could not load this result.",
      openRun: "Open this run",
    },
    technical: {
      title: "Technical record (Harness²)",
      hint: "The harness is the set of instructions the agent works under. This is how each step changed it.",
      experiment: "Experiment",
      size: "Size (k)",
      mode: "Mode",
      runModel: "Model of the runs",
      editorModel: "Model of the editing sessions",
      seed: "Copied files",
      seedValue: (files, size) => `${files} (${size})`,
      rollouts: "Runs",
      sessions: "Editing sessions",
      spent: (done, expected) => `${done} of ${expected}`,
      time: "Time spent, added up",
      lastStep: "Last step",
      selection: "Choice of the result",
      selectionMethods: {
        trivial: "It is the only candidate, so it is offered by rule.",
        only_valid: "It is the only whole result.",
        identical: "All whole results are the same.",
        verified_base:
          "The server's checks passed on a run of the agent as it is, so nothing was changed.",
        failed: "The comparison gave no usable answer.",
        selector:
          "A session compared the candidates without knowing their origin.",
        fallback:
          "The comparison gave no usable answer, so the first candidate was taken.",
        none: "No candidate left a whole result.",
      },
      notCompared: "It was not compared with other results.",
      profile: "Method",
      pool: "Candidates",
      dropped: "Left out, no whole result",
      stages: "Editing sessions",
      keptBase: "No change",
      fellBack: "Proposal rejected, earlier instructions kept",
      attempts: (count) => `${count} ${count === 1 ? "attempt" : "attempts"}`,
      notes: "Notes",
      instructions: "Instructions",
      noInstructions: "No added instructions.",
      openSession: "Open this session",
      runs: "All runs",
      edits: "What each edit did",
      lesson: "Lesson for later",
      lessonHint:
        "Only the editing sessions of later improvements in the same project read it. No ordinary chat receives it.",
      noLesson: "No lesson is kept from this work.",
      lessonCue: "When",
      lessonText: "Lesson",
      lessonEvidence: "Evidence",
      lessonConfidence: "Confidence",
      removeLesson: "Remove lesson",
      removeLessonTitle: "Remove this lesson?",
      removeLessonBody:
        "Later improvements will no longer read it. This cannot be undone.",
      removing: "Removing…",
      lessonRemoved: "The lesson was removed.",
      removeLessonFailed: "Could not remove the lesson.",
    },
  },
  workBoard: {
    description:
      "Hand work to your agents and teams, follow their attempts and reviews, and accept the result.",
    disabledTitle: "The work board is off",
    disabledDescription:
      "An administrator turns it on with work_board.enabled in config.yaml. It needs a database and the local sandbox.",
    loadFailed: "Could not load the work board.",
    retry: "Retry",
    sections: {
      label: "Work sections",
      board: "Board",
      agents: "Agents",
      teams: "Teams",
      inbox: "Inbox",
    },
    columns: {
      backlog: "Backlog",
      todo: "To do",
      in_progress: "In progress",
      in_review: "In review",
      blocked: "Waiting for you",
      done: "Done",
      cancelled: "Cancelled",
    },
    defaultAgent: "Default agent",
    waits: {
      approval: "Waiting for your approval",
      acceptance: "Waiting for you to accept",
      user: "Waiting for you",
      subtask: "A subtask waits for you",
      items: "Waiting for other work",
    },
    phases: {
      queued: "Queued",
      starting: "Starting",
      working: "Working",
      reviewing: "Reviewing",
      checking: "Running the tests",
      planning: "Planning",
      replanning: "Planning again",
    },
    phaseSubtasks: (keys) => `Working on ${keys}`,
    phaseTidy: (keys) => `Final repair round: ${keys}`,
    verdicts: {
      success: "passed",
      partial: "partly passed",
      failed: "failed",
      unverified: "no tests ran",
      interrupted: "interrupted",
      waiting: "waiting",
    },
    priorities: {
      urgent: "Urgent",
      high: "High",
      medium: "Medium",
      low: "Low",
    },
    filters: {
      label: "Filter by assignee",
      all: "All",
      agents: "Agents",
      teams: "Teams",
      mine: "Mine",
    },
    projectFilter: "Project",
    allProjects: "All projects",
    noProject: "No project",
    agentsWorking: (count) =>
      count === 1 ? "1 agent working" : `${count} agents working`,
    showCancelled: "Show cancelled",
    search: "Search work",
    searchPlaceholder: "Name, key or agent",
    display: "Display",
    noMatchesTitle: "No item matches",
    noMatchesDescription:
      "Try other words or another filter. Cancelled items show only when you turn them on under Display.",
    clearFilters: "Clear search and filter",
    columnMenu: (column) => `Actions for ${column}`,
    deleteColumn: (count) =>
      count === 1 ? "Delete the item here" : `Delete all ${count} items here`,
    select: {
      start: "Select",
      stop: "Stop selecting",
      label: "Selected items",
      hint: "Click the items you want",
      pick: (key, title) => `Select ${key}: ${title}`,
      count: (count) => `${count} selected`,
      all: (count) => `Select all ${count}`,
      cancel: (count) =>
        count === 1 ? "Cancel item" : `Cancel ${count} items`,
      cancelled: (count) =>
        count === 1 ? "Item cancelled" : `${count} items cancelled`,
      cancelFailed: "Some items could not be cancelled",
    },
    showSubtasks: "Show subtasks",
    newItem: "New item",
    emptyColumn: "Nothing here",
    dropHere: "Drop here",
    emptyTitle: "No work items yet",
    emptyDescription:
      "Create an item, assign it to an agent or a team, and start it. The card moves across the board as the work and the review go on.",
    moveFailed: "Could not move the item",
    moveNotAllowed:
      "Only Backlog, To do, Done and Cancelled accept a card. The board moves the others.",
    boardLabel: "Work board",
    columnLabel: (column, count) => `${column}, ${count} items`,
    dragInstructions:
      "To move a card, press the space bar, use the arrow keys to reach a column, then press the space bar again. Press escape to cancel.",
    card: {
      updated: (time) => `Updated ${time}`,
      subtasks: (done, total) => `${done}/${total} subtasks`,
      subtaskCount: (count) =>
        `${count} ${count === 1 ? "subtask" : "subtasks"}`,
      subtasksOf: (key, count) =>
        `${count} ${count === 1 ? "subtask" : "subtasks"} of ${key}`,
      doneSubtasks: (count) => `${count} done`,
      doneSubtasksOf: (key, count) =>
        `${count} finished ${count === 1 ? "subtask" : "subtasks"} of ${key}`,
      menu: (key) => `Actions for ${key}`,
      openAction: "Open",
      tokens: (count) => `${count} tokens`,
      unknownModel: "Unknown model",
      unassigned: "Unassigned",
      assignedToAgent: (name) => `Agent: ${name}`,
      assignedToTeam: (name) => `Team: ${name}`,
      assignedToYou: "You",
      priority: (priority) => `Priority: ${priority}`,
      open: (key, title) => `Open ${key}: ${title}`,
      partOf: (key) => `part of ${key}`,
      waitsFor: (keys) => `Waits for ${keys}`,
      afterApproval: (key) => `Starts after you approve ${key}`,
    },
    quick: {
      label: "Give work",
      placeholder: "Add a user management page",
      assign: "Assign and run",
      assigning: "Assigning…",
      files: "Files from",
      noFiles: "Start with an empty folder",
      hint: "The default agent checks the result, then you accept it.",
      hintChat:
        "The agent works on a copy of the chat's files. They go back there when you accept the result.",
      assigned: (key) => `${key} assigned`,
      failed: "Couldn't assign the work",
      notStarted: (key) => `${key} was created, but it could not start`,
      open: "Open",
    },
    dialog: {
      title: "New work item",
      description:
        "Describe the work. Starting the item runs the assignee in a session of its own.",
      titleLabel: "Title",
      titlePlaceholder: "What should be done?",
      descriptionLabel: "Description",
      descriptionPlaceholder: "Details, acceptance criteria, files to look at…",
      project: "Project",
      priority: "Priority",
      status: "Column",
      assignee: "Assignee",
      assigneeNone: "Nobody yet",
      assigneeMe: "Me",
      agentsGroup: "Agents",
      teamsGroup: "Teams",
      reviewer: "Reviewer agent",
      reviewerNone: "No reviewer",
      reviewerHint:
        "The reviewer reads every result and approves it or sends it back with notes.",
      sourceThread: "Source chat ID (optional)",
      sourceThreadPlaceholder: "Chat whose files the work starts from",
      sourceThreadHint:
        "The agents work on a copy of the chat's files. Accepting the result copies the changed files back into the chat.",
      create: "Create item",
      creating: "Creating…",
      created: "Item created",
      createFailed: "Could not create the item",
      noAgents:
        "You have no custom agents yet, so only the default agent can do the work. Create others under Agents.",
      acceptance: "Wait for me to accept the result",
      acceptanceHint:
        "When off, the item is done as soon as the agents finish, and its files go into the source chat by themselves.",
      model: "Model",
      modelHint: "Used by agents that have no model of their own.",
      modelDefault: "Same as default",
      modelInherit: "Same as the item",
      modelOwn: "This agent always uses its own model.",
    },
    actions: {
      approve: "Approve and run",
      runNow: "Run now",
      runNowHint: (keys) =>
        `Runs with the files in the chat as they are, without the result of ${keys}`,
      waitFor: (key) => `Wait for ${key}, then run`,
      waits: "It waits and then starts by itself",
      approving: "Starting…",
      approved: "Approved. The agents start now.",
      approveAndTake: "Approve, accept when it passes",
      approveAndTakeHint:
        "The result goes into the chat as soon as the reviewer approves it. It still waits for you when files clash or points stay open.",
      doHere: "Do it in this chat",
      doHereHint: "Drops this proposal and asks the chat's agent to do it now.",
      approveFailed: "Could not start the work",
      edit: "Edit",
      drop: "Drop",
      dropping: "Dropping…",
      dropped: "Dropped",
      dropFailed: "Could not drop the item",
      accept: "Accept result",
      accepting: "Accepting…",
      accepted: "Result accepted",
      acceptFailed: "Could not accept the result",
      redo: "Redo",
      redoLabel: "What should be different?",
      redoObjection: "Fix what the reviewer still asks for.",
      redoPlaceholder: "Tell the agents what to change…",
      sendRedo: "Send and redo",
      answerLabel: "Your answer or notes",
      answerPlaceholder: "Answer the question, or say how to go on…",
      sendAnswer: "Send and continue",
      sending: "Sending…",
      redoStarted: "Sent. The agents go on with your notes.",
      redoFailed: "Could not run the item again",
      fixPicked: (count) =>
        count === 1 ? "Fix 1 point now" : `Fix ${count} points now`,
      addNote: "Add a note for the agents",
      notesTooLong:
        "This is too long to send at once. Pick fewer points or write less.",
      take: "Take this part as it is",
      taking: "Taking…",
      taken: "Part taken as it is",
      takeFailed: "Could not take this part",
      showFiles: (count) =>
        count === 1 ? "Show the changed file" : `Show ${count} changed files`,
      hideFiles: "Hide the changed files",
    },
    points: {
      kinds: {
        request: "Not what you asked for",
        broken: "Fails in use",
        contract: "Does not fit another part",
        elsewhere: "Needs a change in another part",
        later: "Rare fault",
        extra: "Beyond the request",
        note: "Small point",
      },
      youWrote: (words) => `From your request: ${words}`,
      when: "Shows when",
      proof: "Proof",
      file: "File",
      fix: "Fix",
      details: "Details",
    },
    stops: {
      who: {
        worker: "The agent",
        reviewer: "The reviewer",
        lead: "The lead",
      },
      fixed: (count) =>
        count === 1 ? "1 point is solved." : `${count} points are solved.`,
      samePoint: (open) =>
        open === 1
          ? "1 point still blocks after several fixes."
          : `${open} points still block after several fixes.`,
      rounds: (open) =>
        open === 1
          ? "1 point still blocks and no review rounds are left."
          : `${open} points still block and no review rounds are left.`,
      elsewhere: (open) =>
        `${open === 1 ? "1 point needs" : `${open} points need`} a change outside this part.`,
      asks: (agent) => `${agent} asks you:`,
      asksInThread: (agent) => `${agent} waits for your answer in its session.`,
      runFailed: {
        timeout: (who) => `${who} took longer than allowed.`,
        budget: (who) => `${who} used up its steps or tokens.`,
        cancelled: (who) => `${who} was stopped halfway.`,
        error: (who) => `${who} ran into an error and did not finish.`,
      },
      checks: "The automatic checks found errors in these files:",
      noVerdict: (agent) =>
        `${agent} read the result but did not say whether it passes.`,
      clash: "This part and another one keep changing the same files:",
      approvalOpen:
        "An action waits for your permission in the session. Settle it there before you go on.",
      leadAsks: (key) =>
        key
          ? `The lead needs your answer before it changes the plan (stopped at ${key}):`
          : "The lead needs your answer before it changes the plan:",
      planRejected: "The lead planned twice, and neither plan was usable.",
      baseGone: (keys) =>
        `The result of ${keys} does not come: it was dropped, deleted or closed by hand. Start this on the files in the chat as they are, or drop it.`,
      subtasks: (keys, count) =>
        `${keys} ${count === 1 ? "needs" : "need"} you. Each subtask says why.`,
      interrupted:
        "The system restarted while this was running. Start it again to go on.",
      details: "Error details",
    },
    filesChanged: {
      title: "You changed these files in the meantime",
      body: (folder) =>
        `Nothing was copied yet. Keep both to leave your files as they are and save the item's version in ${folder}.`,
      keepBoth: "Keep both",
      saving: "Saving…",
    },
    attempts: {
      title: "Attempts",
      summary: (attempt, phrases) => `Attempt ${attempt}: ${phrases}`,
      separator: ", ",
      finished: "finished",
      failed: "did not finish",
      approved: (agent) => `approved by ${agent}`,
      approvedLater: (agent, rare) =>
        rare === 1
          ? `approved by ${agent}, 1 rare fault left for the final round`
          : `approved by ${agent}, ${rare} rare faults left for the final round`,
      approvedLeft: (agent, rare) =>
        rare === 1
          ? `approved by ${agent}, 1 rare fault left`
          : `approved by ${agent}, ${rare} rare faults left`,
      changes: (agent) => `${agent} asked for changes`,
      noDecision: (agent) => `${agent} gave no decision`,
      redo: "redone as you asked",
      conflict: "redone because another subtask changed the same files",
      plan: "went on with the changed plan",
      tidy: "final repair round",
      restarted: "started again",
      working: "in progress",
      reviewing: "being reviewed",
      returned: "sent back because the run found errors",
      checking: "the result is being run",
      show: (count, key) =>
        count === 1
          ? `Show the attempt of ${key}`
          : `Show the ${count} attempts of ${key}`,
      hide: (key) => `Hide the attempts of ${key}`,
      none: "No attempts yet.",
      yourNotes: "You asked",
      openSession: "Open session",
      openReview: "Open review",
    },
    parts: {
      title: "Subtasks",
      model: (model) => `Model: ${model}`,
      reviewer: (name) => `Reviewer: ${name}`,
      defaultModel: "default",
      together: (keys) => `can run together with ${keys}`,
    },
    result: {
      title: "Result",
      files: (count) =>
        count === 1 ? "1 file changed" : `${count} files changed`,
      noFiles: "No files changed.",
      deleted: "(deleted)",
      objection: "Still to be changed",
      rare: (count) => `Rare faults left (${count})`,
      rareHint:
        "They show only when things happen to meet, such as two windows saving at once. Pick those you want fixed, or accept the result as it is.",
      extra: (count) => `Suggestions beyond the request (${count})`,
      extraHint:
        "They show only when the result is used in a way you did not speak of. Pick those you want done as well, or accept the result as it is.",
      points: (count) => `Points that do not block (${count})`,
      pointsHint:
        "Pick points to have them fixed now, or accept the result and fix them later.",
      notRun:
        "No agent has run tests on this result as it is now. It was only read.",
      report: "The agents' report",
      moreFiles: (count) =>
        count === 1 ? "Show 1 more file" : `Show ${count} more files`,
      review: (agent) => `Last review by ${agent}`,
      checks: "Automatic checks",
      delivered: (count) =>
        count === 1
          ? "1 file was copied into the chat."
          : `${count} files were copied into the chat.`,
      kept: "The files stay in the item's session.",
      aside:
        "You had changed these files, so the item's version was saved separately:",
    },
    follow: {
      left: "Still open",
      open: (count) => `Not fixed (${count})`,
      before: (count) => `Broken before this work (${count})`,
      rare: (count) => `Rare faults (${count})`,
      extra: (count) => `Suggestions beyond the request (${count})`,
      small: (count) => `Small points (${count})`,
      pickHint: "Pick what a new item should fix.",
      openErrors: (count) =>
        count === 1 ? "1 error not fixed" : `${count} errors not fixed`,
      given: (key, status) => `Given to ${key} · ${status}`,
      followers: "Follow-up work",
      of: (key) => `Follows ${key}`,
      ofLabel: "Follows",
      start: "Open a follow-up",
      startPicked: (count) =>
        count === 1
          ? "Open a follow-up for 1 point"
          : `Open a follow-up for ${count} points`,
      acceptLater: "Accept, fix later",
      acceptLaterHint:
        "Accepts the result, then opens a new item for the picked points.",
      dialogTitle: (key) => `Follow-up to ${key}`,
      fromChat:
        "The agent works on a copy of the chat's files as they are now. They go back there when you accept the result.",
      fromSession: (key) => `The agent starts from the files of ${key}.`,
      titleFor: (count, key) => `Fix ${count} open points of ${key}`,
      beforeProblem: (problem) => `Broken before: ${problem}`,
      others: (keys) =>
        `Also at work on this chat's files: ${keys}. If the agent needs those changes, accept them before you start this item.`,
      replaced:
        "Some of the earlier choices are gone, so defaults stand in. Check the agent, the reviewer and the model.",
      aside: (folder) =>
        `You kept your own version of some files. The agents' version is in ${folder}`,
      keep: "Leave in To do",
      keeping: "Saving…",
      kept: (key) => `${key} is in To do`,
    },
    checks: {
      title: "Checked by running it",
      tests: "Tests",
      pages: "Pages",
      testsPassed: (count) => (count > 0 ? `${count} passed` : "passed"),
      testsFailed: (failed, passed) =>
        failed > 0 ? `${failed} failed, ${passed} passed` : "failed",
      oldFailures: (count, names) =>
        `Failed before this work too (${count}): ${names}`,
      removed: (count, names) => `Tests that are gone (${count}): ${names}`,
      skipped: (count, names) =>
        `Tests that are skipped now (${count}): ${names}`,
      failedTests: (count, names) => `Failing tests (${count}): ${names}`,
      unstable: (count, names) =>
        `Failed once and passed once (${count}): ${names}`,
      missing: (_, names) =>
        `Some tests could not run, because these modules are missing: ${names}`,
      offline: (count, names) =>
        `Need the internet or another service, so not judged (${count}): ${names}`,
      unclear: (count, names) =>
        `Fail now, but it is unknown whether they did before (${count}): ${names}`,
      pagesPassed: (count) =>
        count === 0
          ? "no errors"
          : count === 1
            ? "1 page, no errors"
            : `${count} pages, no errors`,
      pagesFailed: "errors when opened",
      pagesUnsure: "The test environment may be the reason for these:",
      pagesOld: "Broken before this work too:",
      notRun: {
        no_project: () =>
          "The result was not run, because this item belongs to no project.",
        off: () =>
          "The result was not run, because its project has this switched off.",
        no_tests: () => "No tests ran: the project has none.",
        unavailable: () =>
          "The result was not run, because the environment did not respond.",
        timeout: () => "The tests took too long and were stopped.",
        too_big: () =>
          "The result was not run, because the project is too big.",
        missing_library: (name) =>
          name
            ? `The tests could not run: the environment lacks the library ${name}.`
            : "The tests could not run: the environment lacks a library.",
        outside: () =>
          "The tests were not judged: they need the internet or another service, which the test environment does not have.",
        before: () =>
          "Some tests fail, but the state before this work could not be run, so it is unknown whether that is new.",
      },
      pagesNotRun: {
        no_entry: () =>
          "not opened, because it is unclear how the program starts",
        off: () => "not opened, because this is switched off",
        unavailable: () =>
          "not opened, because the environment did not respond",
        timeout: () => "not opened in time",
        too_big: () => "not opened, because the project is too large",
        outside: () =>
          "not judged, because they need the internet or another service, which the test environment does not have",
        no_tables: () =>
          "not judged, because the program starts with an empty database and its tables are made by a separate step",
        before: () =>
          "errors when opened, but the state before this work could not be run, so it is unknown whether they are new",
        no_start: (error) =>
          error
            ? `not opened, because the program does not start in the test environment: ${error}`
            : "not opened, because the program does not start in the test environment",
        missing_library: (name) =>
          name
            ? `not opened, because the environment lacks the library ${name}`
            : "not opened, because the environment lacks a library",
        other: () => "not opened",
      },
      projectOn: (project) => `${project} runs its results.`,
      projectOff: (project) =>
        `${project} does not run its results yet. Switch it on in the project's settings.`,
      noEnvironment:
        "This server offers no environment to run results in. Ask the person who runs it.",
      pickProject: "Pick a project",
      pickProjectHint: "The result is run with the settings of this project.",
      noProjects: "You have no project yet.",
      projectFailed: "Couldn't change the project",
      openSettings: "Open project settings",
      run: "Run now",
      running: "Running… this can take two minutes",
      runFailed: "Couldn't run the result",
      outcomes: {
        returned: "Sent back to the agent",
        passed: "Passed",
        failed: "Errors found",
        not_run: "Not run",
      },
      byOwner: "you asked for it",
    },
    proposal: {
      label: (key, title) => `Work ${key}: ${title}`,
      approvalNote: "Nothing runs until you approve.",
      acceptanceOn:
        "You accept the result before it counts as done, unless you choose to accept it when it passes.",
      startsAfter: (keys) =>
        `Starts by itself once the result of ${keys} is accepted.`,
      approvedThenWaits: (keys) =>
        `Once you approve it, it waits for ${keys} to be accepted and then starts by itself.`,
      acceptanceOff:
        "It counts as done as soon as the agents finish, and the files go into the chat by themselves.",
      copiesToChat:
        "Accepting it copies the changed files into the chat it came from.",
      ready: "The result is ready.",
      doHereMessage: (title) =>
        `This needs no task. Do it yourself in this chat: ${title}`,
      openOnBoard: "Open on the board",
      newerBelow: "The current state is further down.",
      deleted: "This work was deleted.",
      boardOff: "The work board is off.",
      refreshFailed:
        "Could not load the current state. It may have changed since.",
      editTitle: (key) => `Edit ${key}`,
      editDescription: "Nothing runs until you approve the proposal.",
      goal: "Goal",
      reviewerHint: "Checks the result of every subtask.",
      youAdded: "You added",
      takenIn: "Taken into the plan",
      waitsForStep: "Comes in after the step that runs now",
      teamPlans: (lead, members, reviewer) =>
        `After you approve, ${lead} divides the work among: ${members}.${reviewer ? ` ${reviewer} checks every subtask.` : ""}`,
      teamHint: "The team's lead divides the work after you approve.",
      teamReplacesParts:
        "The team's lead divides the work anew after you approve. The subtasks of this proposal are removed.",
      assigneePerPart: "Each subtask has its own agent",
      part: (key) => `Subtask ${key}`,
      remove: (key) => `Remove ${key}`,
      removed: (key) => `${key} will be removed.`,
      undoRemove: "Undo",
      save: "Save",
      saving: "Saving…",
      saved: "Proposal saved",
      saveFailed: "Could not save every change",
    },
    session: { back: "Back to the work item" },
    sheet: {
      loading: "Loading item…",
      notFound: "This item no longer exists.",
      description: "Description",
      noDescription: "No description.",
      assignee: "Assignee",
      reviewer: "Reviewer",
      noReviewer: "None",
      project: "Project",
      priority: "Priority",
      status: "Status",
      start: "Start",
      resume: "Start again",
      stop: "Stop",
      starting: "Starting…",
      stopping: "Stopping…",
      started: "Item started",
      stopped: "Item stopped and moved to To do",
      startFailed: "Could not start the item",
      stopFailed: "Could not stop the item",
      startNeedsAssignee:
        "Assign an agent or a team before you start the item.",
      acceptance: "Wait for me to accept",
      model: "Model",
      updateFailed: "Could not change the item",
      openChat: "Open chat",
      partOf: "Part of",
      openParent: "Open the whole item",
      answerInParent: "Answer in the whole item",
      subtasks: "Subtasks",
      noSubtasks: "No subtasks.",
      history: "History",
      noHistory: "Nothing has happened yet.",
      openThread: "Open session",
      homeThread: "Session",
      sourceThread: "Source chat",
      usage: "Model usage",
      usageRow: (model, tokens, runs) =>
        `${model}: ${tokens} tokens, ${runs === 1 ? "1 run" : `${runs} runs`}`,
      delete: "Delete",
      deleting: (done, total) =>
        total > 1 ? `Deleting ${done}/${total}…` : "Deleting…",
      deleteTitle: (keys, count) =>
        count === 1 ? `Delete ${keys}?` : `Delete ${count} items?`,
      deleteAction: (count) =>
        count === 1 ? "Delete" : `Delete ${count} items`,
      deleteBody:
        "Subtasks, agent sessions and the files in those sessions are deleted too. This cannot be undone. The chats the work came from stay.",
      deleteRunning: (keys) =>
        `Still running, so not deleted: ${keys}. Stop it first.`,
      deleteWaiting: (keys) =>
        `Waiting for a result from here, so it will stop and ask you: ${keys}.`,
      deleted: (count) =>
        count === 1 ? "Item deleted" : `${count} items deleted`,
      deleteFailed: "Could not delete:",
      stopBeforeDelete: "Stop the item before deleting it.",
    },
    history: {
      started: "Started",
      resumed: "Started again",
      work: (round) => `Work round ${round}`,
      review: (round) => `Review of round ${round}`,
      done: "Done",
      blocked: "Waiting for you",
      planned: (count) =>
        count === 1 ? "Planned 1 subtask" : `Planned ${count} subtasks`,
      planRejected: (attempt) => `Plan attempt ${attempt} was not usable`,
      replanned: (key, count) =>
        `Planned again after ${key}: ${count === 1 ? "1 subtask" : `${count} subtasks`}`,
      needsUser: "The lead asks you",
      planChanged: (key) =>
        key
          ? `The lead changed the plan after ${key}`
          : "The lead changed the plan",
      planAdded: (keys) => `Added ${keys}`,
      planKept: (keys) => `Kept ${keys}`,
      planDropped: (key, reason) =>
        reason ? `Dropped ${key}: ${reason}` : `Dropped ${key}`,
      continued: (before, files, from) =>
        `The lead changed the plan: ${[
          before && `${before} runs first`,
          files > 0
            ? `this part keeps its ${files === 1 ? "1 file" : `${files} files`}`
            : "this part stays",
          from && `another agent takes over from ${from}`,
        ]
          .filter(Boolean)
          .join(", ")}`,
      taken: "You took this part as it was",
      replaced: "Replaced by a new plan",
      merged: (key) => `Merged ${key}`,
      mergeConflict: "Two subtasks changed the same file",
      tidy: (keys) =>
        keys
          ? `Final repair round for the rare faults in ${keys}`
          : "Final repair round for the rare faults",
      combinedReview: "Review of the combined result",
      checks: "Result run by the server",
      after: (keys) => `after ${keys}`,
      stopped: "Stopped",
      interrupted: "Interrupted by a restart",
      proposed: "Proposed by an agent",
      startedByItself: "Started by itself",
      waits: (keys) => `Waits for ${keys}`,
      userApproved: "You approved it",
      ready: "Result handed in",
      accepted: "You accepted the result",
      acceptedByItself: "Result handed over without acceptance",
      declined: "You dropped it",
      feedback: "You sent notes",
      added: "You added something",
      addedByLead: "The lead passed on what you added",
      planTookNotes: "The lead took your words into the plan",
      follows: (key) => `Goes on from ${key}`,
      followed: (key, count) =>
        count === 0
          ? `You opened ${key} to go on from here`
          : `You gave ${count === 1 ? "1 point" : `${count} points`} to ${key}`,
      delivered: (count) =>
        count === 1
          ? "1 file copied into the chat"
          : `${count} files copied into the chat`,
      aside: (files) => `Saved next to your version: ${files}`,
      unknown: (kind) => kind,
      by: (agent) => `by ${agent}`,
      runStatus: (status) => `Run: ${status}`,
      verdict: (verdict) => `Checks: ${verdict}`,
      changedFiles: (count) =>
        count === 1 ? "1 file changed" : `${count} files changed`,
      refusedTools: (tools) =>
        `Not run, because they need your approval: ${tools}`,
      approved: "Approved",
      changesRequested: "Changes requested",
      noDecision: "No decision",
      reply: "Reply",
      notes: "Notes",
    },
    roster: {
      sortLabel: "Sort agents",
      sortLastActivity: "Last activity",
      sortRuns: "Runs",
      working: "Working",
      idle: "Idle",
      never: "Never",
      defaultModel: "Default",
      none: "—",
      openAgent: (name) => `Chat with ${name}`,
      teamRole: (team, role) => `${team} · ${role}`,
    },
    teams: {
      description:
        "A team has a lead who splits an item into subtasks, members who do them, and an optional reviewer.",
      newTeam: "New team",
      emptyTitle: "No teams yet",
      emptyDescription:
        "Create a team to give larger items to a lead agent and its members.",
      lead: "Lead",
      reviewer: "Reviewer",
      noReviewer: "None",
      members: "Members",
      noMembers: "No members yet.",
      sources: (agents, count) =>
        `${agents === 1 ? "1 agent" : `${agents} agents`} · ${count === 1 ? "1 model source" : `${count} model sources`}`,
      memberCount: (count) => (count === 1 ? "1 member" : `${count} members`),
      edit: (name) => `Edit ${name}`,
      delete: (name) => `Delete ${name}`,
      deleteTitle: (name) => `Delete the team ${name}?`,
      deleteBody:
        "The team is removed. A team with open work items cannot be deleted.",
      deleting: "Deleting…",
      deleted: "Team deleted",
      deleteFailed: "Could not delete the team",
      saved: "Team saved",
      saveFailed: "Could not save the team",
      createTitle: "New team",
      editTitle: "Edit team",
      dialogDescription:
        "The lead plans the subtasks and gives each to a member. The reviewer checks every result.",
      name: "Name",
      namePlaceholder: "Web team",
      descriptionLabel: "Description",
      descriptionPlaceholder: "What this team works on",
      leadPlaceholder: "Choose the lead agent",
      memberAgent: "Member agent",
      memberRole: "Role",
      rolePlaceholder: "Frontend, tests, docs…",
      addMember: "Add member",
      removeMember: (index) => `Remove member ${index}`,
      save: "Save team",
      saving: "Saving…",
    },
    inbox: {
      description:
        "What waits for you: proposals to approve, results to accept, and agents and chats that need an answer.",
      emptyTitle: "Nothing waits on you",
      emptyDescription:
        "Proposals, finished results and questions from your agents appear here.",
      kinds: {
        work_item: "Work item",
        thread: "Chat",
        harness_result: "Improved request",
      },
      waitingForInput: "Waiting for your answer",
      approval: "Waiting for your approval",
      groups: {
        answer: "Needs your answer",
        result: "Results to accept",
        proposal: "Proposals to approve",
      },
      next: "Next item",
      hide: "Hide from inbox",
      hidden: "Hidden until this chat asks something new",
      undo: "Undo",
      hideFailed: "Could not change the inbox",
      open: {
        approval: "Review proposal",
        acceptance: "Review result",
        user: "Answer",
        subtask: "Answer",
      },
      openThread: "Open chat",
      openSession: "Open session",
      openResult: "Review result",
      reviewResult: "A result is ready for you to review",
      count: (count) =>
        count === 1 ? "1 thing waits for you" : `${count} things wait for you`,
      chatWaits: "Work from this chat waits for you",
    },
  },
};
